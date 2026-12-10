import logging
import uuid

from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError, ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelRequest, ModelResponse, TextPart, UserPromptPart
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deps import AgentDeps
from app.llm.provider import LLMError, LLMRateLimitError, LLMUnavailableError
from app.models import AgentMessage, Conversation

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20
TITLE_CHARS = 80


async def get_conversation(db: AsyncSession, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation | None:
    return await db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
    )


async def load_history(db: AsyncSession, conversation: Conversation) -> list[ModelMessage]:
    result = await db.execute(
        select(AgentMessage)
        .where(AgentMessage.conversation_id == conversation.id, AgentMessage.role.in_(("user", "assistant")))
        .order_by(AgentMessage.created_at.desc(), AgentMessage.id)
        .limit(HISTORY_LIMIT)
    )
    history: list[ModelMessage] = []
    for message in reversed(result.scalars().all()):
        if message.role == "user":
            history.append(ModelRequest(parts=[UserPromptPart(content=message.content)]))
        else:
            history.append(ModelResponse(parts=[TextPart(content=message.content)]))
    return history


def to_llm_error(error: AgentRunError) -> LLMError:
    if isinstance(error, ModelHTTPError):
        logger.warning("Agent model request failed with status %s", error.status_code)
        if error.status_code == 429:
            return LLMRateLimitError("LLM rate limit or quota exceeded")
        if error.status_code >= 500:
            return LLMUnavailableError("LLM provider error")
    elif isinstance(error, ModelAPIError):
        logger.warning("Agent model request failed: %s", type(error).__name__)
        return LLMUnavailableError("LLM request failed")
    return LLMError("Agent run failed")


async def chat(
    deps: AgentDeps,
    agent: Agent[AgentDeps, str],
    message: str,
    conversation: Conversation,
) -> str:
    history = await load_history(deps.db, conversation)
    try:
        result = await agent.run(message, deps=deps, message_history=history)
    except AgentRunError as error:
        raise to_llm_error(error) from error
    reply = result.output.strip()
    if not reply:
        raise LLMError("Agent returned an empty reply")
    deps.db.add_all(
        [
            AgentMessage(user_id=deps.user_id, conversation_id=conversation.id, role="user", content=message),
            AgentMessage(user_id=deps.user_id, conversation_id=conversation.id, role="assistant", content=reply),
        ]
    )
    await deps.db.commit()
    return reply


async def start_conversation(db: AsyncSession, user_id: uuid.UUID, message: str) -> Conversation:
    conversation = Conversation(user_id=user_id, title=message[:TITLE_CHARS])
    db.add(conversation)
    await db.flush()
    return conversation
