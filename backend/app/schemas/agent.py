from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

MAX_MESSAGE_CHARS = 4000


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS)]
    conversation_id: UUID | None = None


class ChatResponse(BaseModel):
    conversation_id: UUID
    reply: str
