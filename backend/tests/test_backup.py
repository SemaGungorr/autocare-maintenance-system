"""Aşama 6: yedekleme/geri yükleme testleri.

Tüm testler geçici SQLite kopyalarında çalışır; canlı `autocare.db` ve
`autocare_autocare-data` Docker volume'una dokunmaz.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

import app.models  # noqa: F401  (SQLAlchemy metadata kaydı için)
from app import backup
from app.backup import BackupError
from app.database import Base

FIXED_NOW = datetime(2026, 12, 12, 15, 30, 45, tzinfo=timezone.utc)


def _make_db(path: Path) -> Path:
    """AutoCare şemasına sahip, FK tutarlı küçük bir test DB'si üretir."""
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE alembic_version ("
                "version_num VARCHAR(32) NOT NULL, "
                "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
            )
        )
        conn.execute(
            text("INSERT INTO alembic_version (version_num) VALUES ('0002_owner_id')")
        )
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, is_active) "
                "VALUES (1, 'backup-test@autocare.local', 'hash', 1)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO vehicles (id, plate, brand, model, year, mileage, owner_id) "
                "VALUES (1, '34 TEST 01', 'Test', 'Model', 2020, 1000, 1)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO maintenances (id, vehicle_id, type, date, mileage, cost) "
                "VALUES (1, 1, 'Yağ Değişimi', '2026-01-01', 1000, 500.00)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO sessions (id, token_hash, user_id, csrf_token, expires_at) "
                "VALUES (1, 'token-hash-1', 1, 'csrf-1', '2030-01-01 00:00:00')"
            )
        )
    engine.dispose()
    return path


def _backup(src: Path, out: Path):
    return backup.backup_database(source=src, output_dir=out, now=FIXED_NOW)


def test_backup_creates_timestamped_verified_copy(tmp_path):
    src = _make_db(tmp_path / "live.db")

    final_path, source_report, backup_report = _backup(src, tmp_path / "backups")

    assert final_path.name == "autocare-backup-20261212T153045Z.db"
    assert final_path.exists()
    assert backup_report.integrity == "ok"
    assert backup_report.foreign_key_violations == []
    assert backup_report.counts == source_report.counts
    assert backup_report.counts == {
        "users": 1,
        "vehicles": 1,
        "maintenances": 1,
        "sessions": 1,
        "alembic_version": 1,
    }
    assert backup_report.alembic_version == "0002_owner_id"
    assert (final_path.stat().st_mode & 0o777) == 0o600


def test_backup_does_not_modify_source(tmp_path):
    src = _make_db(tmp_path / "live.db")
    before = src.read_bytes()

    _backup(src, tmp_path / "backups")

    assert src.read_bytes() == before
    assert not (src.parent / f"{src.name}-journal").exists()
    assert not (src.parent / f"{src.name}-wal").exists()
    assert not (src.parent / f"{src.name}-shm").exists()


def test_backup_works_when_source_file_is_read_only(tmp_path):
    src = _make_db(tmp_path / "live.db")
    src.chmod(0o400)
    try:
        final_path, _, report = _backup(src, tmp_path / "backups")
        assert final_path.exists()
        assert report.integrity == "ok"
    finally:
        src.chmod(0o600)


def test_backup_preserves_existing_backups(tmp_path):
    src = _make_db(tmp_path / "live.db")
    out = tmp_path / "backups"
    out.mkdir()
    old = out / "autocare-backup-20000101T000000Z.db"
    old.write_bytes(b"old-backup")

    _backup(src, out)

    assert old.exists()
    assert old.read_bytes() == b"old-backup"
    assert len(list(out.glob("autocare-backup-*.db"))) == 2


def test_backup_does_not_overwrite_same_timestamp(tmp_path):
    src = _make_db(tmp_path / "live.db")
    out = tmp_path / "backups"

    _backup(src, out)

    with pytest.raises(BackupError, match="zaten var"):
        _backup(src, out)


def test_backup_rejects_corrupt_source_and_cleans_temp_files(tmp_path):
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"this is not a sqlite database" * 100)
    out = tmp_path / "backups"

    with pytest.raises((BackupError, sqlite3.Error)):
        _backup(corrupt, out)

    assert list(out.glob("autocare-backup-*.db")) == []
    assert list(out.glob(".tmp-*")) == []


def test_restore_to_new_copy(tmp_path):
    src = _make_db(tmp_path / "live.db")
    final_path, _, _ = _backup(src, tmp_path / "backups")
    target = tmp_path / "restored" / "copy.db"

    restored, backup_report, restored_report = backup.restore_database(
        backup_path=final_path,
        target_path=target,
        live_db_path=src,
    )

    assert restored == target.resolve()
    assert target.exists()
    assert restored_report.integrity == "ok"
    assert restored_report.counts == backup_report.counts
    assert restored_report.alembic_version == "0002_owner_id"
    assert src.exists()


def test_restore_refuses_existing_target(tmp_path):
    src = _make_db(tmp_path / "live.db")
    final_path, _, _ = _backup(src, tmp_path / "backups")
    target = tmp_path / "existing.db"
    target.write_bytes(b"keep-me")

    with pytest.raises(BackupError, match="Hedef zaten var"):
        backup.restore_database(
            backup_path=final_path, target_path=target, live_db_path=src
        )

    assert target.read_bytes() == b"keep-me"


def test_restore_refuses_live_database_target(tmp_path):
    src = _make_db(tmp_path / "live.db")
    original = src.read_bytes()
    final_path, _, _ = _backup(src, tmp_path / "backups")

    with pytest.raises(BackupError, match="GÜVENLİK"):
        backup.restore_database(
            backup_path=final_path, target_path=src, live_db_path=src
        )

    assert src.read_bytes() == original


def test_restore_refuses_backup_file_as_target(tmp_path):
    src = _make_db(tmp_path / "live.db")
    final_path, _, _ = _backup(src, tmp_path / "backups")
    before = final_path.read_bytes()

    with pytest.raises(BackupError, match="yedek dosyanın kendisi"):
        backup.restore_database(
            backup_path=final_path, target_path=final_path, live_db_path=src
        )

    assert final_path.read_bytes() == before


def test_cli_backup_and_restore(tmp_path, capsys):
    src = _make_db(tmp_path / "live.db")
    out = tmp_path / "out"

    rc = backup.main(["backup", "--source", str(src), "--output-dir", str(out)])
    assert rc == 0
    out_text = capsys.readouterr().out
    assert "YEDEKLEME BAŞARILI" in out_text
    assert "integrity_check: ok" in out_text

    backups = sorted(out.glob("autocare-backup-*.db"))
    assert len(backups) == 1

    target = tmp_path / "restore-copy.db"
    rc = backup.main(
        [
            "restore",
            "--backup",
            str(backups[0]),
            "--target",
            str(target),
            "--live-db",
            str(src),
        ]
    )
    assert rc == 0
    restore_text = capsys.readouterr().out
    assert "GERİ YÜKLEME (AYRI KOPYA) BAŞARILI" in restore_text
    assert target.exists()


def test_cli_restore_refuses_live_target(tmp_path, capsys):
    src = _make_db(tmp_path / "live.db")
    original = src.read_bytes()
    final_path, _, _ = _backup(src, tmp_path / "backups")

    rc = backup.main(
        [
            "restore",
            "--backup",
            str(final_path),
            "--target",
            str(src),
            "--live-db",
            str(src),
        ]
    )

    assert rc == 1
    assert "GÜVENLİK" in capsys.readouterr().err
    assert src.read_bytes() == original


def test_verify_good_and_corrupt(tmp_path, capsys):
    src = _make_db(tmp_path / "live.db")

    assert backup.main(["verify", "--db", str(src)]) == 0
    assert "DOĞRULAMA BAŞARILI" in capsys.readouterr().out

    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"this is not sqlite" * 50)
    assert backup.main(["verify", "--db", str(corrupt)]) == 1
    assert "HATA" in capsys.readouterr().err


def test_container_output_guard_blocks_ephemeral(tmp_path, monkeypatch):
    src = _make_db(tmp_path / "live.db")
    out = tmp_path / "ephemeral"
    monkeypatch.setattr(backup, "_running_in_container", lambda: True)
    monkeypatch.setattr(backup, "_is_mount", lambda path: False)

    with pytest.raises(BackupError, match="kalıcı bir mount"):
        _backup(src, out)

    assert list(out.glob("autocare-backup-*.db")) == []


def test_container_output_guard_allows_mount(tmp_path, monkeypatch):
    src = _make_db(tmp_path / "live.db")
    out = (tmp_path / "mounted").resolve()
    monkeypatch.setattr(backup, "_running_in_container", lambda: True)
    monkeypatch.setattr(backup, "_is_mount", lambda path: path == out)

    final_path, _, report = _backup(src, out)

    assert final_path.exists()
    assert report.integrity == "ok"


def test_resolve_sqlite_path():
    assert backup.resolve_sqlite_path("sqlite:////data/autocare.db") == Path(
        "/data/autocare.db"
    )
    assert backup.resolve_sqlite_path("sqlite:///./autocare.db") == Path("autocare.db")
    with pytest.raises(BackupError):
        backup.resolve_sqlite_path("sqlite:///:memory:")
    with pytest.raises(BackupError):
        backup.resolve_sqlite_path("postgresql://localhost/db")
