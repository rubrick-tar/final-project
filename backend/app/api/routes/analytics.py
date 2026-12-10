from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import AgentRun, User
from app.schemas.agent import AgentStats

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/agent", response_model=AgentStats)
async def agent_stats(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    runs, errors, avg_duration = (
        await db.execute(
            select(
                func.count(AgentRun.id),
                func.count(AgentRun.id).filter(AgentRun.status == "error"),
                func.avg(AgentRun.duration_ms),
            ).where(AgentRun.user_id == current_user.id)
        )
    ).one()
    return AgentStats(
        runs=runs,
        errors=errors,
        error_rate=round(errors / runs, 3) if runs else 0.0,
        avg_duration_ms=round(avg_duration) if avg_duration is not None else None,
    )
