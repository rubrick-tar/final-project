from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b1f4d7a2c953"
down_revision: Union[str, None] = "c5e9a1d7f284"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None
SEARCH = "setweight(to_tsvector('simple', heading), 'A') || setweight(to_tsvector('simple', text), 'D')"


def upgrade() -> None:
    op.create_table(
        "legal_passages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("number", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("article", sa.String(length=64), nullable=False),
        sa.Column("part", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(length=255), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("checked_on", sa.Date(), nullable=False),
        sa.Column("source_url", sa.String(length=255), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH, persisted=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_legal_passages_status", "legal_passages", ["status"])
    op.create_index("ix_legal_passages_search", "legal_passages", ["search"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_index("ix_legal_passages_search", table_name="legal_passages")
    op.drop_index("ix_legal_passages_status", table_name="legal_passages")
    op.drop_table("legal_passages")
