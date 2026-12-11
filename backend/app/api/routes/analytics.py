from datetime import datetime, timedelta, timezone
from typing import get_args

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import AgentRun, Email, EmailCategory, Task, User
from app.schemas.agent import AgentStats
from app.schemas.analytics import EmailStats, TaskStats
from app.services.email_classification import Category, Priority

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


TASK_STATUSES = ("todo", "in_progress", "done")
TASK_PRIORITIES = ("low", "medium", "high")


async def counts(db: AsyncSession, column, condition, keys) -> dict[str, int]:
    found = dict((await db.execute(select(column, func.count()).where(condition).group_by(column))).all())
    return {key: found.get(key, 0) for key in keys}


@router.get("/tasks", response_model=TaskStats)
async def task_stats(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    mine = Task.user_id == current_user.id
    by_status = await counts(db, Task.status, mine, TASK_STATUSES)
    by_priority = await counts(db, Task.priority, mine, TASK_PRIORITIES)
    overdue = await db.scalar(
        select(func.count()).where(mine, Task.status != "done", Task.due_date < datetime.now(timezone.utc))
    )
    return TaskStats(total=sum(by_status.values()), overdue=overdue, by_status=by_status, by_priority=by_priority)


@router.get("/emails", response_model=EmailStats)
async def email_stats(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    inbox = (Email.user_id == current_user.id, Email.is_spam.is_(False))
    total, unread = (
        await db.execute(
            select(func.count(), func.count().filter(Email.is_read.is_(False))).where(*inbox)
        )
    ).one()
    spam = await db.scalar(
        select(func.count()).where(Email.user_id == current_user.id, Email.is_spam.is_(True))
    )
    since = datetime.now(timezone.utc) - timedelta(days=30)
    last_30_days = await db.scalar(select(func.count()).where(*inbox, Email.received_at >= since))
    classified = (
        select(EmailCategory.email_id).where(EmailCategory.user_id == current_user.id).scalar_subquery()
    )
    unclassified = await db.scalar(select(func.count()).where(*inbox, Email.id.not_in(classified)))
    in_inbox = EmailCategory.email_id.in_(select(Email.id).where(*inbox))
    mine = EmailCategory.user_id == current_user.id
    return EmailStats(
        total=total,
        unread=unread,
        spam=spam,
        unclassified=unclassified,
        last_30_days=last_30_days,
        by_category=await counts(db, EmailCategory.category, mine & in_inbox, get_args(Category)),
        by_priority=await counts(db, EmailCategory.priority, mine & in_inbox, get_args(Priority)),
    )
