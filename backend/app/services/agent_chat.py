import json
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

from pydantic_ai import Agent, AgentRunResult
from pydantic_ai.exceptions import AgentRunError, ModelAPIError, ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    RetryPromptPart,
    TextPart,
    TextPartDelta,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.usage import UsageLimits
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deps import AgentDeps
from app.llm.provider import LLMError, LLMRateLimitError, LLMUnavailableError
from app.models import AgentMessage, Conversation

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20
TITLE_CHARS = 80
MAX_TOOL_CONTENT = 4000
CONVERSATIONS_LIMIT = 50
MESSAGES_LIMIT = 500
AGENT_LIMITS = UsageLimits(request_limit=8, tool_calls_limit=12)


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
    elif isinstance(error, UsageLimitExceeded):
        logger.warning("Agent run stopped: %s", error)
    elif isinstance(error, ModelAPIError):
        logger.warning("Agent model request failed: %s", type(error).__name__)
        return LLMUnavailableError("LLM request failed")
    return LLMError("Agent run failed")


def _json(value: object) -> str:
    return json.dumps(value, default=str, ensure_ascii=False)[:MAX_TOOL_CONTENT]


def tool_call_event(part: ToolCallPart) -> dict:
    return {"id": part.tool_call_id, "name": part.tool_name, "args": _json(part.args_as_dict())}


def tool_result_event(part: ToolReturnPart | RetryPromptPart) -> dict:
    content = part.content if isinstance(part, ToolReturnPart) else part.model_response()
    return {"id": part.tool_call_id, "name": part.tool_name, "content": _json(content)}


def _tool_messages(deps: AgentDeps, conversation: Conversation, messages: list[ModelMessage]) -> list[AgentMessage]:
    rows = []
    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                role, event = "tool_call", tool_call_event(part)
                content = event["args"]
            elif isinstance(part, ToolReturnPart | RetryPromptPart) and part.tool_name:
                role, event = "tool", tool_result_event(part)
                content = event["content"]
            else:
                continue
            rows.append(
                AgentMessage(
                    user_id=deps.user_id,
                    conversation_id=conversation.id,
                    role=role,
                    content=content,
                    tool_name=part.tool_name[:64],
                    tool_call_id=(part.tool_call_id or "")[:128] or None,
                )
            )
    return rows


async def _save_turn(
    deps: AgentDeps, conversation: Conversation, message: str, result: AgentRunResult[str]
) -> str:
    reply = result.output.strip()
    if not reply:
        raise LLMError("Agent returned an empty reply")
    rows = [
        AgentMessage(user_id=deps.user_id, conversation_id=conversation.id, role="user", content=message),
        *_tool_messages(deps, conversation, result.new_messages()),
        AgentMessage(user_id=deps.user_id, conversation_id=conversation.id, role="assistant", content=reply),
    ]
    start = datetime.now(UTC)
    for index, row in enumerate(rows):
        row.created_at = start + timedelta(microseconds=index)
    deps.db.add_all(rows)
    conversation.updated_at = func.now()
    await deps.db.commit()
    return reply


async def chat(deps: AgentDeps, agent: Agent[AgentDeps, str], message: str, conversation: Conversation) -> str:
    history = await load_history(deps.db, conversation)
    try:
        result = await agent.run(message, deps=deps, message_history=history, usage_limits=AGENT_LIMITS)
    except AgentRunError as error:
        raise to_llm_error(error) from error
    return await _save_turn(deps, conversation, message, result)


async def stream_chat(
    deps: AgentDeps, agent: Agent[AgentDeps, str], message: str, conversation: Conversation
) -> AsyncIterator[tuple[str, dict]]:
    history = await load_history(deps.db, conversation)
    result = None
    try:
        async with agent.run_stream_events(
            message, deps=deps, message_history=history, usage_limits=AGENT_LIMITS
        ) as events:
            async for event in events:
                if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart) and event.part.content:
                    yield "text", {"delta": event.part.content}
                elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                    yield "text", {"delta": event.delta.content_delta}
                elif isinstance(event, FunctionToolCallEvent):
                    yield "tool_call", tool_call_event(event.part)
                elif isinstance(event, FunctionToolResultEvent):
                    yield "tool_result", tool_result_event(event.part)
                elif isinstance(event, AgentRunResultEvent):
                    result = event.result
    except AgentRunError as error:
        raise to_llm_error(error) from error
    if result is None:
        raise LLMError("Agent run ended without a result")
    yield "reply", {"reply": await _save_turn(deps, conversation, message, result)}


async def list_conversations(db: AsyncSession, user_id: uuid.UUID) -> list[Conversation]:
    query = (
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc(), Conversation.id)
        .limit(CONVERSATIONS_LIMIT)
    )
    return list((await db.execute(query)).scalars())


async def list_messages(db: AsyncSession, conversation: Conversation) -> list[AgentMessage]:
    query = (
        select(AgentMessage)
        .where(AgentMessage.conversation_id == conversation.id)
        .order_by(AgentMessage.created_at, AgentMessage.id)
        .limit(MESSAGES_LIMIT)
    )
    return list((await db.execute(query)).scalars())


async def start_conversation(db: AsyncSession, user_id: uuid.UUID, message: str) -> Conversation:
    conversation = Conversation(user_id=user_id, title=message[:TITLE_CHARS])
    db.add(conversation)
    await db.flush()
    return conversation
