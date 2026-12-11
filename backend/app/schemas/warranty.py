from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Product = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class WarrantyRuleCreate(BaseModel):
    product: Product
    months: int = Field(ge=1, le=120)


class WarrantyRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product: str
    months: int
    created_at: datetime
