from fastapi import APIRouter, Depends, HTTPException, status
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.agent import get_agent
from app.agent.deps import AgentDeps
from app.api.deps import get_current_user
from app.api.routes.emails import llm_http_error
from app.database.session import get_db
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMProvider
from app.models import User
from app.schemas.agent import ChatRequest, ChatResponse
from app.services import agent_chat

router = APIRouter(prefix="/agent", tags=["agent"])


def agent_dependency() -> Agent[AgentDeps, str]:
    try:
        return get_agent()
    except LLMError as error:
        raise llm_http_error(error) from error


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
    agent: Agent[AgentDeps, str] = Depends(agent_dependency),
):
    conversation = None
    if body.conversation_id is not None:
        conversation = await agent_chat.get_conversation(db, current_user.id, body.conversation_id)
        if conversation is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    try:
        conversation, reply = await agent_chat.chat(AgentDeps(db, current_user.id, llm), agent, body.message, conversation)
    except LLMError as error:
        raise llm_http_error(error) from error
    return ChatResponse(conversation_id=conversation.id, reply=reply)
