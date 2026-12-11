import sqlalchemy as sa
from alembic import op

revision: str = "a3c9d71e5b46"
down_revision: str | None = "e1a7c5d93b24"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("emails", sa.Column("body", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("emails", "body")
