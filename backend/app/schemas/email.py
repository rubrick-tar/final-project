from datetime import datetime
from uuid import UUID

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.services.email_reply import MAX_REPLY_CHARS, ReplyStyle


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
    is_spam: bool
    summary: str | None
    category: str | None = None
    priority: str | None = None


class EmailPage(BaseModel):
    items: list[EmailRead]
    total: int
    limit: int
    offset: int


class SpamUpdate(BaseModel):
    is_spam: bool


class ClassifyBatchResult(BaseModel):
    classified: int
    failed: int
    remaining: int
    stopped_by_limit: bool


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


class DraftRequest(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REPLY_CHARS)]
    subject: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None = None


class DraftRead(BaseModel):
    draft_id: str


class SendRequest(DraftRequest):
    confirm: Literal[True]


class SendRead(BaseModel):
    message_id: str
