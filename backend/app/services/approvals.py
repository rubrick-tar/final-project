import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deps import AgentDeps
from app.models import ActionApproval


async def request_approval(deps: AgentDeps, tool_name: str, arguments: dict) -> dict:
    approval = ActionApproval(
        user_id=deps.user_id, conversation_id=deps.conversation_id, tool_name=tool_name, arguments=arguments
    )
    deps.db.add(approval)
    await deps.db.flush()
    return {
        "status": "pending_approval",
        "approval_id": str(approval.id),
        "message": "This action is waiting for the user's approval in the app. It has not been done yet.",
    }


async def list_approvals(
    db: AsyncSession, user_id: uuid.UUID, status: str | None = None, conversation_id: uuid.UUID | None = None
) -> list[ActionApproval]:
    query = select(ActionApproval).where(ActionApproval.user_id == user_id)
    if status:
        query = query.where(ActionApproval.status == status)
    if conversation_id:
        query = query.where(ActionApproval.conversation_id == conversation_id)
    return list((await db.execute(query.order_by(ActionApproval.created_at, ActionApproval.id).limit(100))).scalars())


async def get_approval(db: AsyncSession, user_id: uuid.UUID, approval_id: uuid.UUID) -> ActionApproval | None:
    return await db.scalar(
        select(ActionApproval).where(ActionApproval.id == approval_id, ActionApproval.user_id == user_id)
    )


def resolve(approval: ActionApproval, status: str) -> None:
    approval.status = status
    approval.resolved_at = datetime.now(UTC)
