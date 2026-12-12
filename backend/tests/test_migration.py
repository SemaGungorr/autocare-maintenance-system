"""Alembic baseline ve owner_id migration'ı üzerinde gerçek DB testleri.

Testler geçici SQLite dosyaları üzerinde çalışır; kullanıcının canlı
veritabanına dokunmaz.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
INI_PATH = BACKEND_DIR / "alembic.ini"

EXPECTED_TABLES = {
    "alembic_version",
    "maintenances",
    "sessions",
    "users",
    "vehicles",
}
EXPECTED_BASELINE_INDEXES = {
    ("ix_maintenances_date", "maintenances", 0),
    ("ix_maintenances_id", "maintenances", 0),
    ("ix_maintenances_vehicle_id", "maintenances", 0),
    ("ix_sessions_expires_at", "sessions", 0),
    ("ix_sessions_id", "sessions", 0),
    ("ix_sessions_token_hash", "sessions", 1),
    ("ix_sessions_user_id", "sessions", 0),
    ("ix_users_email", "users", 1),
    ("ix_users_id", "users", 0),
    ("ix_vehicles_id", "vehicles", 0),
    ("ix_vehicles_plate", "vehicles", 1),
}
EXPECTED_BASELINE_COLUMNS = {
    "users": {"id", "email", "password_hash", "is_active", "created_at"},
    "sessions": {
        "id",
        "token_hash",
        "user_id",
        "csrf_token",
        "expires_at",
        "revoked_at",
        "created_at",
    },
    "vehicles": {"id", "plate", "brand", "model", "year", "mileage", "created_at"},
    "maintenances": {"id", "vehicle_id", "type", "date", "mileage", "cost"},
}


def _alembic(db_path: Path, *arguments: str) -> str:
    env = os.environ.copy()
    env["AUTOCARE_DATABASE_URL"] = f"sqlite:///{db_path}"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(INI_PATH), *arguments],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, "\n".join(
        (f"alembic {' '.join(arguments)} başarısız:", result.stdout, result.stderr)
    )
    return result.stdout + result.stderr


def _connect(db_path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


def _indexes(connection: sqlite3.Connection) -> set[tuple[str, str, int]]:
    """Açıkça CREATE INDEX ile oluşturulmuş indeksler (name, table, unique)."""
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
    ]
    result: set[tuple[str, str, int]] = set()
    for table in tables:
        for row in connection.execute(f'PRAGMA index_list("{table}")'):
            # origin='c' -> CREATE INDEX; 'u'/'pk' otomatik kısıt indeksleri.
            if row[3] == "c":
                result.add((row[1], table, row[2]))
    return result


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _seed_pre_migration_rows(db_path: Path) -> None:
    connection = _connect(db_path)
    try:
        connection.execute(
            "INSERT INTO users (id, email, password_hash, is_active, created_at) "
            "VALUES (1, 'mevcut@autocare.local', 'scrypt$16384$8$1$salt$hash', 1, CURRENT_TIMESTAMP)"
        )
        # İkinci kullanıcı sonradan eklenmiş olsa bile mevcut araç ilk kullanıcıya aittir.
        connection.execute(
            "INSERT INTO users (id, email, password_hash, is_active, created_at) "
            "VALUES (2, 'ikinci@autocare.local', 'scrypt$16384$8$1$salt$hash', 1, CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO sessions "
            "(id, token_hash, user_id, csrf_token, expires_at, revoked_at, created_at) "
            "VALUES (1, ?, 1, ?, '2099-01-01 00:00:00', NULL, CURRENT_TIMESTAMP)",
            ("token-ozeti", "csrf-token"),
        )
        connection.execute(
            "INSERT INTO vehicles "
            "(id, plate, brand, model, year, mileage, created_at) "
            "VALUES (1, '34 SK 098', 'Honda', 'Civic', 2026, 10000, CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO maintenances (id, vehicle_id, type, date, mileage, cost) "
            "VALUES (1, 1, 'Yağ Değişimi', '2026-11-20', 8500, 8500.00)"
        )
        connection.commit()
    finally:
        connection.close()


def test_baseline_revision_matches_existing_schema(tmp_path):
    db_path = tmp_path / "baseline.db"
    _alembic(db_path, "upgrade", "0001_baseline")

    connection = _connect(db_path)
    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert tables == EXPECTED_TABLES
        assert _indexes(connection) == EXPECTED_BASELINE_INDEXES
        for table, columns in EXPECTED_BASELINE_COLUMNS.items():
            assert _columns(connection, table) == columns
    finally:
        connection.close()


def test_upgrade_preserves_rows_backfills_owner_and_is_reversible(tmp_path):
    db_path = tmp_path / "migration.db"
    _alembic(db_path, "upgrade", "0001_baseline")
    _seed_pre_migration_rows(db_path)

    _alembic(db_path, "upgrade", "head")

    connection = _connect(db_path)
    try:
        assert connection.execute(
            "SELECT plate, brand, model, year, mileage FROM vehicles WHERE id=1"
        ).fetchone() == ("34 SK 098", "Honda", "Civic", 2026, 10000)
        assert connection.execute(
            "SELECT type, date, mileage, cost FROM maintenances WHERE id=1"
        ).fetchone() == ("Yağ Değişimi", "2026-11-20", 8500, 8500.0)
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
        assert connection.execute(
            "SELECT user_id, revoked_at FROM sessions WHERE id=1"
        ).fetchone() == (1, None)
        # Mevcut araç en küçük id'li (mevcut) kullanıcıya atanır.
        assert connection.execute("SELECT owner_id FROM vehicles WHERE id=1").fetchone()[0] == 1
        assert "owner_id" in _columns(connection, "vehicles")

        foreign_keys = connection.execute("PRAGMA foreign_key_list(vehicles)").fetchall()
        assert any(
            row[2] == "users" and row[3] == "owner_id" and row[6] == "CASCADE"
            for row in foreign_keys
        ), foreign_keys

        indexes = _indexes(connection)
        assert ("ix_vehicles_owner_id", "vehicles", 0) in indexes
        assert ("ix_vehicles_plate", "vehicles", 0) in indexes
        # SQLite UNIQUE kısıtı sqlite_autoindex olarak görünür; kolonları doğrulanır.
        owner_plate_unique = any(
            {
                info[2]
                for info in connection.execute(f'PRAGMA index_info("{item[1]}")')
            }
            == {"owner_id", "plate"}
            for item in connection.execute("PRAGMA index_list(vehicles)")
            if item[2] == 1
        )
        assert owner_plate_unique

        # Aynı plaka farklı kullanıcılar için kabul edilir.
        connection.execute(
            "INSERT INTO vehicles (owner_id, plate, brand, model, year, mileage, created_at) "
            "VALUES (2, '34 SK 098', 'Honda', 'Civic', 2026, 10000, CURRENT_TIMESTAMP)"
        )
        connection.commit()
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        # Global benzersizliği geri getirebilmek için test satırını temizliyoruz.
        connection.execute("DELETE FROM vehicles WHERE owner_id=2")
        connection.commit()
    finally:
        connection.close()

    # Geri alma: sahiplik kolonu kalkar, veriler korunur, global plaka kısıtı döner.
    _alembic(db_path, "downgrade", "0001_baseline")
    connection = _connect(db_path)
    try:
        assert "owner_id" not in _columns(connection, "vehicles")
        assert ("ix_vehicles_plate", "vehicles", 1) in _indexes(connection)
        assert connection.execute("SELECT COUNT(*) FROM vehicles").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM maintenances").fetchone()[0] == 1
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()

    # Tekrar ileri uygulanabilir (idempotent olmayan migration doğrulaması).
    _alembic(db_path, "upgrade", "head")
    connection = _connect(db_path)
    try:
        assert connection.execute("SELECT owner_id FROM vehicles").fetchone()[0] == 1
        # Kullanıcı bazlı benzersizlik: aynı plaka ikinci kullanıcıya da eklenebilir.
        connection.execute(
            "INSERT INTO vehicles (owner_id, plate, brand, model, year, mileage, created_at) "
            "VALUES (2, '34 SK 098', 'Honda', 'Civic', 2026, 10000, CURRENT_TIMESTAMP)"
        )
        connection.commit()
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()
