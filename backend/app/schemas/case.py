from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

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
