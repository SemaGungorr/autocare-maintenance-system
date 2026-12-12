"""Alembic ortamı: uygulamanın DB URL'sini ve modellerini kullanır.

SQLite'ta batch modu açıktır. `owner_id` migration'ı tabloyu yeniden
oluşturduğu için yabancı anahtar kontrolleri geçici olarak kapatılır;
böylece `vehicles` drop edilirken `maintenances` kayıtları cascade ile
silinmez.
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import context
from sqlalchemy import text

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import models  # noqa: E402,F401  (metadata kaydı için)
from app.database import Base, engine  # noqa: E402
from app.settings import settings  # noqa: E402

config = context.config
# Yüzde karakterleri ConfigParser için kaçırılmalıdır.
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        render_as_batch=True,
        compare_type=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        is_sqlite = connection.dialect.name == "sqlite"
        if is_sqlite:
            # connect event'i FK'yi açar; batch kopyalama öncesi kapatıyoruz.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        try:
            with context.begin_transaction():
                context.run_migrations()
        finally:
            if is_sqlite:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
