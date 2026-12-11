import sqlalchemy as sa
from alembic import op

revision: str = "c8e2b4f6a190"
down_revision: str | None = "a3c9d71e5b46"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rma_cases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("case_type", sa.String(32), server_default="Other", nullable=False),
        sa.Column("status", sa.String(32), server_default="New", nullable=False),
        sa.Column("customer_name", sa.String(255)),
        sa.Column("customer_email", sa.String(255)),
        sa.Column("product_name", sa.String(255)),
        sa.Column("product_model", sa.String(255)),
        sa.Column("serial_number", sa.String(128)),
        sa.Column("purchase_date", sa.Date()),
        sa.Column("proof_of_purchase", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("issue_description", sa.Text()),
        sa.Column("desired_resolution", sa.Text()),
        sa.Column("warranty_status", sa.String(32)),
        sa.Column("warranty_reasons", sa.JSON()),
        sa.Column("missing_info", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "number", name="uq_rma_cases_user_number"),
    )
    op.create_index("ix_rma_cases_user_id", "rma_cases", ["user_id"])
    op.create_index("ix_rma_cases_user_status", "rma_cases", ["user_id", "status"])
    op.create_index("ix_rma_cases_customer_email", "rma_cases", ["customer_email"])
    op.create_index("ix_rma_cases_serial_number", "rma_cases", ["serial_number"])
    op.create_table(
        "case_emails",
        sa.Column("case_id", sa.Uuid(), sa.ForeignKey("rma_cases.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("email_id", sa.Uuid(), sa.ForeignKey("emails.id", ondelete="CASCADE"), primary_key=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "warranty_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product", sa.String(255), nullable=False),
        sa.Column("months", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_warranty_rules_user_id", "warranty_rules", ["user_id"])


def downgrade() -> None:
    op.drop_table("warranty_rules")
    op.drop_table("case_emails")
    op.drop_table("rma_cases")
