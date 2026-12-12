""" Araçlara kullanıcı sahipliği ekler.

Mevcut araçlar en küçük id'li kullanıcıya (mevcut hesaba) atanır.
Plaka benzersizliği globalden "kullanıcı + plaka" ikilisine taşınır;
böylece iki kullanıcı aynı plakayı kullanabilir ve 409 ile varlık
sızdırılmaz.

Revision ID: 0002_owner_id
Revises: 0001_baseline
Create Date: 2026-11-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_owner_id"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

BACKFILL_SQL = """
UPDATE vehicles
SET owner_id = (SELECT id FROM users ORDER BY id LIMIT 1)
WHERE owner_id IS NULL
"""


def _fk_was_enabled() -> bool:
    value = op.get_bind().execute(sa.text("PRAGMA foreign_keys")).scalar()
    return value == 1


def upgrade() -> None:
    # SQLite batch modu tabloyu yeniden oluşturur. FK kontrolleri açıksa
    # eski vehicles tablosunun drop'u maintenances kayıtlarını siler.
    fk_enabled = _fk_was_enabled()
    if fk_enabled:
        op.get_bind().exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        with op.batch_alter_table("vehicles") as batch_op:
            batch_op.add_column(sa.Column("owner_id", sa.Integer(), nullable=True))
            batch_op.create_foreign_key(
                "fk_vehicles_owner_id",
                "users",
                ["owner_id"],
                ["id"],
                ondelete="CASCADE",
            )
            batch_op.drop_index("ix_vehicles_plate")
            batch_op.create_index("ix_vehicles_plate", ["plate"], unique=False)
            batch_op.create_index("ix_vehicles_owner_id", ["owner_id"], unique=False)
            batch_op.create_unique_constraint(
                "uq_vehicles_owner_plate", ["owner_id", "plate"]
            )

        op.execute(BACKFILL_SQL)

        with op.batch_alter_table("vehicles") as batch_op:
            batch_op.alter_column(
                "owner_id", existing_type=sa.Integer(), nullable=False
            )
    finally:
        if fk_enabled:
            op.get_bind().exec_driver_sql("PRAGMA foreign_keys=ON")


def downgrade() -> None:
    fk_enabled = _fk_was_enabled()
    if fk_enabled:
        op.get_bind().exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        with op.batch_alter_table("vehicles") as batch_op:
            batch_op.drop_constraint("uq_vehicles_owner_plate", type_="unique")
            batch_op.drop_index("ix_vehicles_owner_id")
            batch_op.drop_constraint("fk_vehicles_owner_id", type_="foreignkey")
            batch_op.drop_column("owner_id")
            batch_op.drop_index("ix_vehicles_plate")
            batch_op.create_index("ix_vehicles_plate", ["plate"], unique=True)
    finally:
        if fk_enabled:
            op.get_bind().exec_driver_sql("PRAGMA foreign_keys=ON")
