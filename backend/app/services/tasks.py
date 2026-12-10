import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Email, Task
from app.schemas.task import TaskCreate, TaskUpdate

MAX_LIMIT = 200


class SourceEmailNotFoundError(Exception):
    pass


async def list_tasks(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    status: str | None = None,
    priority: str | None = None,
    due_after: datetime | None = None,
    due_before: datetime | None = None,
    exclude_done: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[Task]:
    query = select(Task).where(Task.user_id == user_id)
    if status:
        query = query.where(Task.status == status)
    if exclude_done:
        query = query.where(Task.status != "done")
    if priority:
        query = query.where(Task.priority == priority)
    if due_after is not None:
        query = query.where(Task.due_date >= due_after)
    if due_before is not None:
        query = query.where(Task.due_date < due_before)
    query = query.order_by(Task.due_date.asc().nulls_last(), Task.created_at.desc(), Task.id).limit(limit).offset(offset)
    return list((await db.execute(query)).scalars())


async def list_overdue(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> list[Task]:
    return await list_tasks(db, user_id, due_before=now, exclude_done=True, limit=MAX_LIMIT)


async def list_upcoming(db: AsyncSession, user_id: uuid.UUID, now: datetime, days: int) -> list[Task]:
    return await list_tasks(
        db, user_id, due_after=now, due_before=now + timedelta(days=days), exclude_done=True, limit=MAX_LIMIT
    )


async def get_task(db: AsyncSession, user_id: uuid.UUID, task_id: uuid.UUID) -> Task | None:
    return await db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))


async def _ensure_own_email(db: AsyncSession, user_id: uuid.UUID, email_id: uuid.UUID) -> None:
    if await db.scalar(select(Email.id).where(Email.id == email_id, Email.user_id == user_id)) is None:
        raise SourceEmailNotFoundError


async def create_task(db: AsyncSession, user_id: uuid.UUID, data: TaskCreate, commit: bool = True) -> Task:
    if data.source_email_id is not None:
        await _ensure_own_email(db, user_id, data.source_email_id)
    task = Task(user_id=user_id, **data.model_dump())
    db.add(task)
    if not commit:
        await db.flush()
        return task
    await db.commit()
    await db.refresh(task)
    return task


async def update_task(db: AsyncSession, task: Task, data: TaskUpdate) -> Task:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    await db.commit()
    await db.refresh(task)
    return task


async def delete_task(db: AsyncSession, task: Task) -> None:
    await db.delete(task)
    await db.commit()
