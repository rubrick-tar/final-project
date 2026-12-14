import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic_ai import Agent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.agent import get_agent
from app.agent.deps import AgentDeps
from app.api.deps import get_current_user, limit_expensive
from app.api.routes.emails import get_owned_email, llm_http_error, reply_via_provider
from app.database.session import get_db
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMProvider
from app.models import ActionApproval, Conversation, RmaCase, User
from app.schemas.agent import (
    AgentMessageRead,
    ApprovalRead,
    ApprovalResult,
    ChatRequest,
    ChatResponse,
    ConversationRead,
)
from app.services import agent_chat, approvals
from app.services.cases import STATUSES
from app.services.email_reply import MAX_REPLY_CHARS
from app.services.rules_import import TooManyRules
from app.services.sales_insights import add_rules

router = APIRouter(prefix="/agent", tags=["agent"])


def agent_dependency() -> Agent[AgentDeps, str]:
    try:
        return get_agent()
    except LLMError as error:
        raise llm_http_error(error) from error


async def resolve_conversation(db: AsyncSession, user: User, body: ChatRequest) -> Conversation:
    if body.conversation_id is None:
        return await agent_chat.start_conversation(db, user.id, body.message)
    return await get_owned_conversation(db, body.conversation_id, user)


async def get_owned_conversation(db: AsyncSession, conversation_id: UUID, user: User) -> Conversation:
    conversation = await agent_chat.get_conversation(db, user.id, conversation_id)
    if conversation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conversation


@router.post("/chat", response_model=ChatResponse, dependencies=[Depends(limit_expensive)])
async def chat(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
    agent: Agent[AgentDeps, str] = Depends(agent_dependency),
):
    conversation = await resolve_conversation(db, current_user, body)
    deps = AgentDeps(db, current_user.id, llm, conversation.id)
    try:
        reply = await agent_chat.chat(deps, agent, body.message, conversation)
    except LLMError as error:
        raise llm_http_error(error) from error
    pending = await approvals.list_approvals(db, current_user.id, "pending", conversation.id)
    return ChatResponse(conversation_id=conversation.id, reply=reply, approvals=pending)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat/stream", dependencies=[Depends(limit_expensive)])
async def chat_stream(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
    agent: Agent[AgentDeps, str] = Depends(agent_dependency),
):
    conversation = await resolve_conversation(db, current_user, body)
    deps = AgentDeps(db, current_user.id, llm, conversation.id)

    async def events():
        try:
            async for name, data in agent_chat.stream_chat(deps, agent, body.message, conversation):
                if name != "reply":
                    yield sse(name, data)
                    continue
                pending = await approvals.list_approvals(db, current_user.id, "pending", conversation.id)
                response = ChatResponse(conversation_id=conversation.id, reply=data["reply"], approvals=pending)
                yield sse("done", response.model_dump(mode="json"))
        except LLMError as error:
            await db.rollback()
            failure = llm_http_error(error)
            yield sse("error", {"status": failure.status_code, "detail": failure.detail})

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await agent_chat.list_conversations(db, current_user.id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[AgentMessageRead])
async def list_messages(
    conversation_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    return await agent_chat.list_messages(db, await get_owned_conversation(db, conversation_id, current_user))


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    await db.delete(await get_owned_conversation(db, conversation_id, current_user))
    await db.commit()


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
    if approval.tool_name == "update_case_status":
        case = await db.scalar(
            select(RmaCase).where(RmaCase.id == UUID(arguments["case_id"]), RmaCase.user_id == user.id)
        )
        if case is None or arguments.get("status") not in STATUSES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Approval has invalid arguments")
        case.status = arguments["status"]
        return {"case_id": str(case.id), "status": case.status}
    if approval.tool_name == "save_email_drafts":
        drafts = arguments.get("drafts")
        if not isinstance(drafts, list) or not all(isinstance(item, dict) for item in drafts):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Approval has invalid arguments")
        saved, failed = [], []
        for item in drafts:
            body = str(item.get("body", "")).strip()
            try:
                if not body or len(body) > MAX_REPLY_CHARS:
                    raise ValueError("invalid body")
                email = await get_owned_email(db, UUID(str(item.get("email_id"))), user)
                saved.append({"number": item.get("number"), "draft_id": await reply_via_provider(db, email, body, send=False)})
            except (HTTPException, ValueError):
                failed.append(item.get("number"))
        return {"saved": saved, "failed": failed}
    if approval.tool_name == "close_cases":
        items = arguments.get("cases")
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Approval has invalid arguments")
        closed, skipped = [], []
        for item in items:
            try:
                key = UUID(str(item.get("case_id")))
            except ValueError:
                skipped.append(item.get("number"))
                continue
            case = await db.scalar(select(RmaCase).where(RmaCase.id == key, RmaCase.user_id == user.id))
            if case is None or case.status != "Waiting for Information":
                skipped.append(item.get("number"))
                continue
            case.status = "Closed"
            closed.append(case.number)
        return {"closed": closed, "skipped": skipped}
    if approval.tool_name == "add_warranty_rules":
        items = arguments.get("rules")
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Approval has invalid arguments")
        try:
            added, skipped = await add_rules(db, user.id, items)
        except TooManyRules:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Too many warranty rules")
        return {"added": added, "skipped": skipped}
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown action")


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
