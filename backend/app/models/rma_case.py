import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RmaCase(Base):
    __tablename__ = "rma_cases"
    __table_args__ = (
        UniqueConstraint("user_id", "number", name="uq_rma_cases_user_number"),
        Index("ix_rma_cases_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    case_type: Mapped[str] = mapped_column(String(32), default="Other", server_default="Other")
    status: Mapped[str] = mapped_column(String(32), default="New", server_default="New")
    customer_name: Mapped[str | None] = mapped_column(String(255))
    customer_email: Mapped[str | None] = mapped_column(String(255), index=True)
    product_name: Mapped[str | None] = mapped_column(String(255))
    product_model: Mapped[str | None] = mapped_column(String(255))
    serial_number: Mapped[str | None] = mapped_column(String(128), index=True)
    purchase_date: Mapped[date | None] = mapped_column(Date)
    proof_of_purchase: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    issue_description: Mapped[str | None] = mapped_column(Text)
    desired_resolution: Mapped[str | None] = mapped_column(Text)
    warranty_status: Mapped[str | None] = mapped_column(String(32))
    warranty_reasons: Mapped[list | None] = mapped_column(JSON)
    missing_info: Mapped[list | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CaseEmail(Base):
    __tablename__ = "case_emails"

    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rma_cases.id", ondelete="CASCADE"), primary_key=True)
    email_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("emails.id", ondelete="CASCADE"), primary_key=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WarrantyRule(Base):
    __tablename__ = "warranty_rules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product: Mapped[str] = mapped_column(String(255))
    months: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
