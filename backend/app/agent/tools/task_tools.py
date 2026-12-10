import uuid
from datetime import UTC, date, datetime, time
from typing import Literal

from pydantic import BaseModel, ValidationError
from pydantic_ai import RunContext

from app.agent.deps import AgentDeps
from app.agent.tools.email_tools import NOT_FOUND, owned_email
from app.models import Task
from app.schemas.task import TaskCreate, TaskUpdate
from app.services import followups, task_extraction
from app.services import tasks as task_service
from app.services.approvals import request_approval

TASK_NOT_FOUND = "Task not found."
MAX_BATCH = 20
Priority = Literal["low", "medium", "high"]
Status = Literal["todo", "in_progress", "done"]


def _task(task: Task) -> dict:
    return {
        "id": str(task.id),
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "source_email_id": str(task.source_email_id) if task.source_email_id else None,
    }


def _due(day: date | None) -> datetime | None:
    return datetime.combine(day, time(), tzinfo=UTC) if day else None


def _invalid(error: ValidationError) -> str:
    return "Invalid task: " + "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())


async def find_followups(ctx: RunContext[AgentDeps]) -> list[dict]:
    """List the user's emails that ask for a reply and have not been answered yet."""
    await followups.refresh_followups(ctx.deps.db, ctx.deps.user_id, datetime.now(UTC))
    return [
        {
            "email_id": str(email.id),
            "sender": email.sender,
            "subject": email.subject,
            "received_at": email.received_at.isoformat(),
            "reason": item.reason,
        }
        for item, email in await followups.list_followups(ctx.deps.db, ctx.deps.user_id)
    ]


async def extract_tasks(ctx: RunContext[AgentDeps], email_id: str) -> list[dict] | str:
    """Suggest tasks found in one email of the user. Nothing is created.

    Args:
        email_id: The email id from search_emails.
    """
    email = await owned_email(ctx, email_id)
    if email is None:
        return NOT_FOUND
    return [item.model_dump(mode="json") for item in await task_extraction.extract_tasks(email, ctx.deps.llm)]


class NewTask(BaseModel):
    title: str
    description: str | None = None
    priority: Priority = "medium"
    due_date: date | None = None
    source_email_id: str | None = None


async def create_task(ctx: RunContext[AgentDeps], tasks: list[NewTask]) -> dict | str:
    """Create tasks for the user. One task is created at once; several tasks wait for the user's approval.

    Args:
        tasks: The tasks to create, at most 20.
    """
    if not 1 <= len(tasks) <= MAX_BATCH:
        return f"Give from 1 to {MAX_BATCH} tasks."
    items = []
    for item in tasks:
        if item.source_email_id is not None and await owned_email(ctx, item.source_email_id) is None:
            return NOT_FOUND
        try:
            items.append(
                TaskCreate(
                    title=item.title,
                    description=item.description,
                    priority=item.priority,
                    due_date=_due(item.due_date),
                    source_email_id=item.source_email_id,
                )
            )
        except ValidationError as error:
            return _invalid(error)
    if len(items) > 1:
        return await request_approval(
            ctx.deps, "create_task", {"tasks": [item.model_dump(mode="json") for item in items]}
        )
    return _task(await task_service.create_task(ctx.deps.db, ctx.deps.user_id, items[0]))


async def get_tasks(
    ctx: RunContext[AgentDeps], filter: Literal["all", "overdue", "upcoming"] = "all", days: int = 7
) -> list[dict]:
    """List the user's tasks.

    Args:
        filter: all tasks, overdue open tasks, or open tasks due in the next days.
        days: For upcoming, how many days ahead to look, from 1 to 90.
    """
    now = datetime.now(UTC)
    if filter == "overdue":
        items = await task_service.list_overdue(ctx.deps.db, ctx.deps.user_id, now)
    elif filter == "upcoming":
        items = await task_service.list_upcoming(ctx.deps.db, ctx.deps.user_id, now, max(1, min(days, 90)))
    else:
        items = await task_service.list_tasks(ctx.deps.db, ctx.deps.user_id, limit=task_service.MAX_LIMIT)
    return [_task(task) for task in items]


async def update_task(
    ctx: RunContext[AgentDeps],
    task_id: str,
    status: Status | None = None,
    title: str | None = None,
    priority: Priority | None = None,
    due_date: date | None = None,
) -> dict | str:
    """Change one task of the user. Set status to done to complete it. Only the given fields change.

    Args:
        task_id: The task id from get_tasks.
        status: todo, in_progress or done.
        title: A new title.
        priority: low, medium or high.
        due_date: A new deadline date.
    """
    try:
        task = await task_service.get_task(ctx.deps.db, ctx.deps.user_id, uuid.UUID(task_id))
    except ValueError:
        task = None
    if task is None:
        return TASK_NOT_FOUND
    changes = {"status": status, "title": title, "priority": priority, "due_date": _due(due_date)}
    try:
        data = TaskUpdate(**{key: value for key, value in changes.items() if value is not None})
    except ValidationError as error:
        return _invalid(error)
    return _task(await task_service.update_task(ctx.deps.db, task, data))


TASK_TOOLS = [find_followups, extract_tasks, create_task, get_tasks, update_task]
