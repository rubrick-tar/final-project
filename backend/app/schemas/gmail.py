from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.services.auto_sync import SyncSchedule


class AuthorizeUrl(BaseModel):
    authorize_url: str


class ConnectedAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email_address: str
    created_at: datetime
    sync_schedule: str
    auto_scan: bool
    last_synced_at: datetime | None
    sync_error: str | None


class AccountSettings(BaseModel):
    sync_schedule: SyncSchedule
    auto_scan: bool
