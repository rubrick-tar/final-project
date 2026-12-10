from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.agent import get_agent
from app.agent.deps import AgentDeps
from app.api.deps import get_current_user
from app.api.routes.emails import get_owned_email, llm_http_error, reply_via_provider
from app.database.session import get_db
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMProvider
from app.models import ActionApproval, User
from app.schemas.agent import ApprovalRead, ApprovalResult, ChatRequest, ChatResponse
from app.schemas.task import TaskCreate
from app.services import agent_chat, approvals
from app.services import tasks as task_service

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
    if body.conversation_id is None:
        conversation = await agent_chat.start_conversation(db, current_user.id, body.message)
    else:
        conversation = await agent_chat.get_conversation(db, current_user.id, body.conversation_id)
        if conversation is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    deps = AgentDeps(db, current_user.id, llm, conversation.id)
    try:
        reply = await agent_chat.chat(deps, agent, body.message, conversation)
    except LLMError as error:
        raise llm_http_error(error) from error
    pending = await approvals.list_approvals(db, current_user.id, "pending", conversation.id)
    return ChatResponse(conversation_id=conversation.id, reply=reply, approvals=pending)


@router.get("/approvals", response_model=list[ApprovalRead])
async def list_approvals(
    status_filter: Literal["pending", "approved", "rejected"] | None = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await approvals.list_approvals(db, current_user.id, status_filter)


async def get_pending(db: AsyncSession, approval_id: UUID, user: User) -> ActionApproval:
    approval = await approvals.get_approval(db, user.id, approval_id)
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    if approval.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "Approval is already resolved")
    return approval


async def execute(db: AsyncSession, approval: ActionApproval, user: User) -> dict:
    arguments = approval.arguments
    if approval.tool_name == "save_email_draft":
        email = await get_owned_email(db, UUID(arguments["email_id"]), user)
        return {"draft_id": await reply_via_provider(db, email, arguments["body"], send=False)}
    if approval.tool_name == "create_task":
        try:
            items = [TaskCreate.model_validate(item) for item in arguments["tasks"]]
            created = [await task_service.create_task(db, user.id, item, commit=False) for item in items]
        except (ValidationError, task_service.SourceEmailNotFoundError) as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Approval has invalid arguments") from error
        return {"task_ids": [str(task.id) for task in created]}
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown action")


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalResult)
async def approve(approval_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    approval = await get_pending(db, approval_id, current_user)
    result = await execute(db, approval, current_user)
    approvals.resolve(approval, "approved")
    await db.commit()
    await db.refresh(approval)
    return ApprovalResult(approval=approval, result=result)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalResult)
async def reject(approval_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    approval = await get_pending(db, approval_id, current_user)
    approvals.resolve(approval, "rejected")
    await db.commit()
    await db.refresh(approval)
    return ApprovalResult(approval=approval)
