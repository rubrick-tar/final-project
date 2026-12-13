from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.services.cases import CaseStatus


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    case_type: str
    status: str
    customer_name: str | None
    customer_email: str | None
    product_name: str | None
    product_model: str | None
    serial_number: str | None
    purchase_date: date | None
    proof_of_purchase: bool
    issue_description: str | None
    desired_resolution: str | None
    warranty_status: str | None
    created_at: datetime
    updated_at: datetime


class CaseEmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sender: str
    subject: str
    snippet: str | None
    body: str | None
    received_at: datetime


class CaseDetail(CaseRead):
    warranty_reasons: list[str]
    missing_info: list[str]
    emails: list[CaseEmailRead]


class CasePage(BaseModel):
    items: list[CaseRead]
    total: int


class CaseStatusUpdate(BaseModel):
    status: CaseStatus


class CaseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_name: str | None = Field(default=None, max_length=255)
    customer_email: EmailStr | None = None
    product_name: str | None = Field(default=None, max_length=255)
    product_model: str | None = Field(default=None, max_length=255)
    serial_number: str | None = Field(default=None, max_length=128)
    purchase_date: date | None = None
    proof_of_purchase: bool | None = None
    issue_description: str | None = Field(default=None, max_length=2000)
    desired_resolution: str | None = Field(default=None, max_length=1000)

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_none(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value


class CaseStats(BaseModel):
    total: int
    by_status: dict[str, int]
    by_type: dict[str, int]
    by_warranty: dict[str, int]
    needs_attention: int


class ScanResult(BaseModel):
    scanned: int
    cases_created: int
    failed: int
    remaining: int
    stopped_by_limit: bool
