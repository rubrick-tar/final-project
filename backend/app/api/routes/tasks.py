from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import Task, User
from app.schemas.task import Priority, Status, TaskCreate, TaskRead, TaskUpdate
from app.services import tasks as task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


def now() -> datetime:
    return datetime.now(timezone.utc)


async def get_owned_task(task_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> Task:
    task = await task_service.get_task(db, current_user.id, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


@router.get("", response_model=list[TaskRead])
async def list_tasks(
    status_filter: Status | None = Query(None, alias="status"),
    priority: Priority | None = None,
    limit: int = Query(100, ge=1, le=task_service.MAX_LIMIT),
    offset: int = Query(0, ge=0, le=1_000_000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await task_service.list_tasks(
        db, current_user.id, status=status_filter, priority=priority, limit=limit, offset=offset
    )


@router.get("/overdue", response_model=list[TaskRead])
async def overdue(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await task_service.list_overdue(db, current_user.id, now())


@router.get("/upcoming", response_model=list[TaskRead])
async def upcoming(
    days: int = Query(7, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await task_service.list_upcoming(db, current_user.id, now(), days)


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create(body: TaskCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        return await task_service.create_task(db, current_user.id, body)
    except task_service.SourceEmailNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email not found") from None


@router.get("/{task_id}", response_model=TaskRead)
async def read(task: Task = Depends(get_owned_task)):
    return task


@router.patch("/{task_id}", response_model=TaskRead)
async def update(body: TaskUpdate, task: Task = Depends(get_owned_task), db: AsyncSession = Depends(get_db)):
    return await task_service.update_task(db, task, body)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(task: Task = Depends(get_owned_task), db: AsyncSession = Depends(get_db)):
    await task_service.delete_task(db, task)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
