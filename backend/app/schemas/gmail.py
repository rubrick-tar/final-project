from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AuthorizeUrl(BaseModel):
    authorize_url: str


class ConnectedAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_address: str
    created_at: datetime
