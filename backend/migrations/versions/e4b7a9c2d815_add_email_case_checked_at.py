import sqlalchemy as sa
from alembic import op

revision: str = "e4b7a9c2d815"
down_revision: str | None = "c8e2b4f6a190"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("emails", sa.Column("case_checked_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("emails", "case_checked_at")
