import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.provider import LLMProvider


@dataclass
class AgentDeps:
    db: AsyncSession
    user_id: uuid.UUID
    llm: LLMProvider
    conversation_id: uuid.UUID | None = None
