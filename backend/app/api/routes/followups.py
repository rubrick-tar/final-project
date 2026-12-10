from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.followup import FollowUpRead
from app.services import followups

router = APIRouter(prefix="/follow-ups", tags=["follow-ups"])


@router.get("", response_model=list[FollowUpRead])
async def list_followups(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await followups.refresh_followups(db, current_user.id, datetime.now(timezone.utc))
    return [
        FollowUpRead(
            id=item.id,
            reason=item.reason,
            created_at=item.created_at,
            email_id=email.id,
            sender=email.sender,
            subject=email.subject,
            snippet=email.snippet,
            received_at=email.received_at,
        )
        for item, email in await followups.list_followups(db, current_user.id)
    ]


@router.post("/{followup_id}/resolve", status_code=status.HTTP_204_NO_CONTENT)
async def resolve(followup_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if not await followups.resolve_followup(db, current_user.id, followup_id, datetime.now(timezone.utc)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Follow-up not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
