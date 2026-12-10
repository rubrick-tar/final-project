from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_MESSAGE_CHARS = 4000


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS)]
    conversation_id: UUID | None = None


class ApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID | None
    tool_name: str
    arguments: dict
    status: str
    created_at: datetime
    resolved_at: datetime | None


class ChatResponse(BaseModel):
    conversation_id: UUID
    reply: str
    approvals: list[ApprovalRead] = []


class ApprovalResult(BaseModel):
    approval: ApprovalRead
    result: dict | None = None


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime


class AgentMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    tool_name: str | None
    tool_call_id: str | None
    created_at: datetime


class AgentStats(BaseModel):
    runs: int
    errors: int
    error_rate: float
    avg_duration_ms: int | None
