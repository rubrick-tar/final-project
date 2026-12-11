import sqlalchemy as sa
from alembic import op

revision: str = "e1a7c5d93b24"
down_revision: str | None = "d5e8a3f1c902"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("emails", sa.Column("is_spam", sa.Boolean(), server_default="false", nullable=False))


def downgrade() -> None:
    op.drop_column("emails", "is_spam")
