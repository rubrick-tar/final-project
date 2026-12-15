"""add sales records

Revision ID: c5e9a1d7f284
Revises: b4d8f2a6c371
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5e9a1d7f284"
down_revision: str | None = "b4d8f2a6c371"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sales_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("serial_number", sa.String(length=128), nullable=False),
        sa.Column("serial_key", sa.String(length=128), nullable=False),
        sa.Column("product", sa.String(length=255), nullable=False),
        sa.Column("model", sa.String(length=255), nullable=True),
        sa.Column("sold_on", sa.Date(), nullable=False),
        sa.Column("channel", sa.String(length=64), nullable=True),
        sa.Column("order_number", sa.String(length=64), nullable=True),
        sa.Column("customer_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "serial_key", name="uq_sales_records_user_serial"),
    )
    op.create_index("ix_sales_records_user_id", "sales_records", ["user_id"])
    op.create_index("ix_sales_records_serial_key", "sales_records", ["serial_key"])


def downgrade() -> None:
    op.drop_index("ix_sales_records_serial_key", table_name="sales_records")
    op.drop_index("ix_sales_records_user_id", table_name="sales_records")
    op.drop_table("sales_records")
