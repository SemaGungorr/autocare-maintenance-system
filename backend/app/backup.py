"""AutoCare SQLite yedekleme ve geri yükleme aracı.

Canlı veritabanını yalnızca OKUR. Geri yükleme yalnızca yeni (var olmayan)
bir hedef dosyaya yazar; canlı DB yolunun üzerine yazmayı reddeder.
Otomatik silme/temizlik yapmaz.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .settings import settings

APP_TABLES = ("users", "vehicles", "maintenances", "sessions", "alembic_version")
DEFAULT_BACKUP_DIR = Path("backup")
BACKUP_PREFIX = "autocare-backup-"


class BackupError(RuntimeError):
    """Kullanıcıya gösterilecek güvenli/eyleme dönük hata."""


@dataclass(frozen=True)
class DatabaseReport:
    path: Path
    size_bytes: int
    integrity: str
    foreign_key_violations: list[tuple]
    counts: dict[str, int | None]
    alembic_version: str | None


def _is_memory_db(path: str) -> bool:
    normalized = path.strip().lower()
    return normalized == ":memory:" or normalized.startswith("file::memory:")


def resolve_sqlite_path(database_url: str) -> Path:
    """SQLite URL'sini dosya yoluna çözer. Yalnızca dosya tabanlı SQLite destekler."""
    if not database_url.startswith("sqlite"):
        raise BackupError(
            f"Yalnızca SQLite dosya veritabanları desteklenir: {database_url!r}"
        )
    if _is_memory_db(database_url):
        raise BackupError("Bellek içi SQLite veritabanı yedeklenemez/geri yüklenemez.")

    # sqlite:////absolute/path.db -> /absolute/path.db
    # sqlite:///relative/path.db  -> relative/path.db
    if database_url.startswith("sqlite:////"):
        raw = database_url[len("sqlite:////") - 1 :]
    elif database_url.startswith("sqlite:///"):
        raw = database_url[len("sqlite:///") :]
    else:
        # sqlite:///<path> dışı biçimler (örn. sqlite://) belirsizdir.
        raise BackupError(
            "Desteklenmeyen SQLite URL biçimi. Beklenen: sqlite:///./dosya.db veya sqlite:////tam/yol.db"
        )

    # sqlite:///file:...?mode=ro gibi URI biçimlerini reddetme: yol kısmını al.
    raw = raw.split("?", 1)[0]
    if not raw or _is_memory_db(raw):
        raise BackupError("SQLite dosya yolu çözümlenemedi.")
    return Path(raw).expanduser()


def configured_database_path() -> Path:
    return resolve_sqlite_path(settings.database_url)


def _connect_ro(path: Path) -> sqlite3.Connection:
    # mode=ro: canlı DB'ye yazma açmaz; dosya yoksa hata verir.
    # as_uri() boşluk/özel karakterleri güvenli biçimde yüzde-kodlar.
    uri = path.resolve().as_uri()
    return sqlite3.connect(f"{uri}?mode=ro", uri=True)


def _connect_rw(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.as_posix())


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def _counts(conn: sqlite3.Connection, tables: Iterable[str] = APP_TABLES) -> dict[str, int | None]:
    counts: dict[str, int | None] = {}
    for table in tables:
        if _table_exists(conn, table):
            counts[table] = int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
        else:
            counts[table] = None
    return counts


def _alembic_version(conn: sqlite3.Connection) -> str | None:
    if not _table_exists(conn, "alembic_version"):
        return None
    row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    return str(row[0]) if row and row[0] is not None else None


def inspect_database(path: Path) -> DatabaseReport:
    if not path.exists():
        raise BackupError(f"Veritabanı dosyası bulunamadı: {path}")
    if not path.is_file():
        raise BackupError(f"Veritabanı yolu dosya değil: {path}")

    conn = _connect_ro(path)
    try:
        integrity_rows = conn.execute("PRAGMA integrity_check").fetchall()
        integrity = "; ".join(str(row[0]) for row in integrity_rows) if integrity_rows else "unknown"
        fk_violations = [tuple(row) for row in conn.execute("PRAGMA foreign_key_check").fetchall()]
        counts = _counts(conn)
        version = _alembic_version(conn)
    finally:
        conn.close()

    return DatabaseReport(
        path=path,
        size_bytes=path.stat().st_size,
        integrity=integrity,
        foreign_key_violations=fk_violations,
        counts=counts,
        alembic_version=version,
    )


def _format_report(report: DatabaseReport) -> str:
    lines = [
        f"  yol: {report.path}",
        f"  boyut: {report.size_bytes} bayt",
        f"  integrity_check: {report.integrity}",
        f"  foreign_key_check: {'ok' if not report.foreign_key_violations else f'{len(report.foreign_key_violations)} ihlal'}",
        f"  alembic_version: {report.alembic_version or '(yok)'}",
        "  tablolar:",
    ]
    for table, count in report.counts.items():
        value = "yok" if count is None else str(count)
        lines.append(f"    - {table}: {value}")
    if report.foreign_key_violations:
        for violation in report.foreign_key_violations[:10]:
            lines.append(f"    ! fk_ihlal: {violation}")
    return "\n".join(lines)


def _assert_report_healthy(report: DatabaseReport, *, label: str) -> None:
    """Zorunlu kapı: integrity_check 'ok' olmalı.

    foreign_key_check ihlalleri engellemez; raporda uyarı olarak gösterilir.
    """
    if report.integrity != "ok":
        raise BackupError(f"{label} integrity_check başarısız: {report.integrity}")


def _running_in_container() -> bool:
    return Path("/.dockerenv").exists()


def _is_mount(path: Path) -> bool:
    return os.path.ismount(path)


def _ensure_persistent_output(output_dir: Path) -> None:
    """Docker konteynerinde yedeğin geçici writable layer'a yazılmasını engeller.

    Konteyner içinde çıktı dizini (veya bir üst dizini) kalıcı bir mount
    olmalıdır. Aksi halde yedek yalnızca konteynerin geçici katmanında kalır.
    """
    if not _running_in_container():
        return
    probe = output_dir.resolve()
    while probe != Path("/"):
        if _is_mount(probe):
            return
        probe = probe.parent
    raise BackupError(
        "Docker konteyneri içinde yedek dizini kalıcı bir mount değil. "
        "Host'taki backend/backup klasörünü bind-mount edip --output-dir ile belirtin "
        '(örn. docker compose run --rm -v "$(pwd)/backend/backup:/backup" ... '
        "--output-dir /backup)."
    )


def _timestamp_utc(now: datetime | None = None) -> str:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    return current.strftime("%Y%m%dT%H%M%SZ")


def backup_database(
    *,
    source: Path | None = None,
    output_dir: Path = DEFAULT_BACKUP_DIR,
    now: datetime | None = None,
) -> tuple[Path, DatabaseReport, DatabaseReport]:
    """SQLite Online Backup API ile tutarlı yedek alır.

    Kaynağı salt-okunur açar. Yedeği önce geçici dosyaya yazar, doğrular,
    sonra atomik olarak son ada taşır. Eski yedekleri silmez.
    """
    source_path = (source or configured_database_path()).expanduser()
    if not source_path.exists():
        raise BackupError(f"Kaynak veritabanı bulunamadı: {source_path}")
    if not source_path.is_file():
        raise BackupError(f"Kaynak veritabanı dosya değil: {source_path}")
    source_path = source_path.resolve()

    output_dir = output_dir.expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_dir = output_dir.resolve()
    _ensure_persistent_output(output_dir)

    stamp = _timestamp_utc(now)
    final_path = output_dir / f"{BACKUP_PREFIX}{stamp}.db"
    tmp_path = output_dir / f".tmp-{BACKUP_PREFIX}{stamp}-{os.getpid()}.db"

    if final_path.exists():
        raise BackupError(
            f"Hedef yedek adı zaten var (üzerine yazılmayacak): {final_path}"
        )

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = _connect_ro(source_path)
        dst_conn = _connect_rw(tmp_path)
        # Online Backup API: kaynak DB'yi tutarlı biçimde kopyalar.
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except Exception:
        if dst_conn is not None:
            dst_conn.close()
            dst_conn = None
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    try:
        source_report = inspect_database(source_path)
        backup_report = inspect_database(tmp_path)
        # Zorunlu kapı: yedeğin kendisi bozulmamış olmalı.
        _assert_report_healthy(backup_report, label="Yedek")
        # Satır sayısı/alembic farkı canlı yazma veya eşzamanlı migration
        # kaynaklı olabilir; bu yüzden sert hata değil, raporda not edilir.
        os.replace(tmp_path, final_path)
        try:
            # Yedekler parola hash'i/oturum token'ları içerebilir; yalnızca sahibine aç.
            os.chmod(final_path, 0o600)
        except OSError:
            pass
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    final_report = inspect_database(final_path)
    return final_path, source_report, final_report


def restore_database(
    *,
    backup_path: Path,
    target_path: Path,
    live_db_path: Path | None = None,
) -> tuple[Path, DatabaseReport, DatabaseReport]:
    """Yedeği YENİ bir hedef dosyaya geri yükler.

    Canlı DB'nin üzerine HİÇBİR KOŞULDA yazmaz. Hedef mevcutsa reddeder;
    üzerine yazma/force seçeneği bilinçli olarak yoktur.
    """
    backup_path = backup_path.expanduser().resolve()
    if not backup_path.exists() or not backup_path.is_file():
        raise BackupError(f"Yedek dosyası bulunamadı: {backup_path}")

    target_path = target_path.expanduser().resolve()
    live_path = (live_db_path or configured_database_path()).expanduser().resolve()

    if target_path == live_path:
        raise BackupError(
            "GÜVENLİK: Hedef, canlı veritabanı yolu ile aynı. "
            "Canlı DB'nin üzerine yazma reddedildi."
        )
    if target_path == backup_path:
        raise BackupError("Hedef dosya yedek dosyanın kendisi olamaz.")

    if target_path.exists():
        raise BackupError(
            f"Hedef zaten var (üzerine yazılmayacak): {target_path}. "
            "Yeni/var olmayan ayrı bir hedef yol verin."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_name(f".tmp-restore-{os.getpid()}-{target_path.name}")

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = _connect_ro(backup_path)
        dst_conn = _connect_rw(tmp_path)
        # Backup API ile geri yükleme: dosya içeriği tutarlı kopyalanır.
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except Exception:
        if dst_conn is not None:
            dst_conn.close()
            dst_conn = None
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    try:
        backup_report = inspect_database(backup_path)
        restored_report = inspect_database(tmp_path)
        _assert_report_healthy(restored_report, label="Geri yüklenen kopya")
        if restored_report.counts != backup_report.counts:
            raise BackupError(
                "Geri yükleme doğrulaması başarısız: satır sayıları yedekle eşleşmiyor."
            )
        if restored_report.alembic_version != backup_report.alembic_version:
            raise BackupError(
                "Geri yükleme doğrulaması başarısız: alembic_version eşleşmiyor."
            )
        os.replace(tmp_path, target_path)
        try:
            os.chmod(target_path, 0o600)
        except OSError:
            pass
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    final_report = inspect_database(target_path)
    return target_path, backup_report, final_report


def verify_database(*, db_path: Path) -> DatabaseReport:
    report = inspect_database(db_path.expanduser().resolve())
    _assert_report_healthy(report, label="Veritabanı")
    return report


def _print_backup_result(final_path: Path, source: DatabaseReport, backup: DatabaseReport) -> None:
    print("YEDEKLEME BAŞARILI")
    print(f"Kaynak (salt-okunur): {source.path}")
    print(f"Yedek dosyası:        {final_path}")
    print("Doğrulama:")
    print(_format_report(backup))
    if backup.counts != source.counts:
        print(
            "NOT: Kaynak yedekleme sırasında değişmiş olabilir; satır sayıları farklı. "
            "Yedek kendi içinde tutarlı (integrity_check ok)."
        )
    if backup.alembic_version != source.alembic_version:
        print("NOT: alembic_version kaynakla farklı (eşzamanlı migration olabilir).")
    if backup.foreign_key_violations:
        print(
            f"UYARI: yedekte {len(backup.foreign_key_violations)} foreign_key_check ihlali var "
            "(integrity_check ok)."
        )


def _print_restore_result(target: Path, backup: DatabaseReport, restored: DatabaseReport) -> None:
    print("GERİ YÜKLEME (AYRI KOPYA) BAŞARILI")
    print(f"Yedek:        {backup.path}")
    print(f"Hedef kopya:  {target}")
    print("Doğrulama:")
    print(_format_report(restored))
    if restored.foreign_key_violations:
        print(
            f"UYARI: geri yüklenen kopyada "
            f"{len(restored.foreign_key_violations)} foreign_key_check ihlali var "
            "(integrity_check ok)."
        )


def _print_verify_result(report: DatabaseReport) -> None:
    print("DOĞRULAMA BAŞARILI")
    print(_format_report(report))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.backup",
        description="AutoCare SQLite yedekleme/geri yükleme aracı (canlı DB'ye yazmaz).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    backup = sub.add_parser("backup", help="SQLite Online Backup API ile yedek alır.")
    backup.add_argument(
        "--source",
        help="Kaynak SQLite dosyası veya sqlite:/// URL'i. Varsayılan: AUTOCARE_DATABASE_URL/DATABASE_URL.",
    )
    backup.add_argument(
        "--output-dir",
        default=str(DEFAULT_BACKUP_DIR),
        help="Yedeğin yazılacağı dizin (varsayılan: ./backup).",
    )

    restore = sub.add_parser(
        "restore",
        help="Yedeği yeni bir test/hedef kopyaya geri yükler (canlı DB'ye asla yazmaz).",
    )
    restore.add_argument("--backup", required=True, help="Yedek .db dosyası.")
    restore.add_argument(
        "--target",
        required=True,
        help="Oluşturulacak YENİ hedef dosya yolu (mevcut olmamalı).",
    )
    restore.add_argument(
        "--live-db",
        help="Korunacak canlı DB yolu/URL'i (varsayılan: yapılandırılmış DB).",
    )

    verify = sub.add_parser("verify", help="Bir DB dosyasını salt-okunur doğrular.")
    verify.add_argument("--db", required=True, help="Doğrulanacak SQLite dosyası.")

    return parser


def _resolve_source_arg(value: str | None) -> Path:
    if not value:
        return configured_database_path()
    if value.startswith("sqlite:"):
        return resolve_sqlite_path(value)
    return Path(value).expanduser()


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "backup":
            source = _resolve_source_arg(args.source)
            final_path, source_report, backup_report = backup_database(
                source=source,
                output_dir=Path(args.output_dir),
            )
            _print_backup_result(final_path, source_report, backup_report)
            return 0

        if args.command == "restore":
            live_db = _resolve_source_arg(args.live_db) if args.live_db else configured_database_path()
            target, backup_report, restored_report = restore_database(
                backup_path=Path(args.backup),
                target_path=Path(args.target),
                live_db_path=live_db,
            )
            _print_restore_result(target, backup_report, restored_report)
            return 0

        if args.command == "verify":
            report = verify_database(db_path=Path(args.db))
            _print_verify_result(report)
            return 0

        parser.error(f"Bilinmeyen komut: {args.command}")
        return 2
    except BackupError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 1
    except sqlite3.Error as exc:
        print(f"HATA: SQLite işlemi başarısız: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
