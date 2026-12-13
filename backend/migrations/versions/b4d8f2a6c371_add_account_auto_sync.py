"""add account auto sync settings

Revision ID: b4d8f2a6c371
Revises: a9d3e5b7c142
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4d8f2a6c371"
down_revision: str | None = "a9d3e5b7c142"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("connected_accounts", sa.Column("sync_schedule", sa.String(length=16), server_default="off", nullable=False))
    op.add_column("connected_accounts", sa.Column("auto_scan", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("connected_accounts", sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("connected_accounts", sa.Column("sync_error", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("connected_accounts", "sync_error")
    op.drop_column("connected_accounts", "last_synced_at")
    op.drop_column("connected_accounts", "auto_scan")
    op.drop_column("connected_accounts", "sync_schedule")
