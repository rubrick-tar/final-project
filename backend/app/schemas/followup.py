from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class FollowUpRead(BaseModel):
    id: UUID
    reason: str
    created_at: datetime
    email_id: UUID
    sender: str
    subject: str
    snippet: str | None
    received_at: datetime
