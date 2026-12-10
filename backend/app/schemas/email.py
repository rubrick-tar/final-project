from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.services.email_reply import ReplyStyle


class EmailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    connected_account_id: UUID
    thread_id: str | None
    sender: str
    subject: str
    snippet: str | None
    received_at: datetime
    has_attachments: bool
    is_read: bool
    summary: str | None
    category: str | None = None
    priority: str | None = None


class EmailPage(BaseModel):
    items: list[EmailRead]
    total: int
    limit: int
    offset: int


class SyncResult(BaseModel):
    created: int


class ClassificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    priority: str
    is_manual: bool


class SummaryRead(BaseModel):
    summary: str


class ReplyRequest(BaseModel):
    style: ReplyStyle = "neutral"


class ReplyRead(BaseModel):
    reply: str
