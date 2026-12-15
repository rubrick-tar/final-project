from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SaleRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    serial_number: str
    product: str
    model: str | None
    sold_on: date
    channel: str | None
    order_number: str | None
    customer_email: str | None
    created_at: datetime


class SaleRecordPage(BaseModel):
    items: list[SaleRecordRead]
    total: int
