from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import Task
from tests import test_followups as followup_data
from tests.test_agent_email_tools import run, script
from tests.test_classification_routes import OTHER, add_email, login

__all__ = ["script"]


async def add_task(session_maker, user_id, title="T", **fields):
    async with session_maker() as db:
        task = Task(user_id=user_id, title=title, **fields)
        db.add(task)
        await db.commit()
        return task.id


async def test_create_task_from_own_email(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    task = await run(
        client, headers, script, "create_task",
        tasks=[{"title": " Send report ", "priority": "high", "due_date": "2030-01-15", "source_email_id": str(email_id)}],
    )
    assert task["title"] == "Send report" and task["priority"] == "high" and task["status"] == "todo"
    assert task["due_date"].startswith("2030-01-15T00:00:00")
    assert task["source_email_id"] == str(email_id)
    async with session_maker() as db:
        assert (await db.execute(select(Task))).scalar_one().user_id == user_id


async def test_create_task_rejects_other_users_email_and_bad_title(client, session_maker, script):
    other_id, _ = await login(client, OTHER)
    foreign = await add_email(session_maker, other_id)
    _, headers = await login(client)

    assert await run(client, headers, script, "create_task", tasks=[{"title": "X", "source_email_id": str(foreign)}]) == "Email not found."
    assert (await run(client, headers, script, "create_task", tasks=[{"title": "   "}])).startswith("Invalid task")
    assert (await run(client, headers, script, "create_task", tasks=[])).startswith("Give from 1")
    async with session_maker() as db:
        assert (await db.execute(select(Task))).first() is None


async def test_get_tasks_filters_and_isolation(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    now = datetime.now(UTC)
    overdue = await add_task(session_maker, user_id, "Overdue", due_date=now - timedelta(days=1))
    soon = await add_task(session_maker, user_id, "Soon", due_date=now + timedelta(days=2))
    await add_task(session_maker, user_id, "Later", due_date=now + timedelta(days=30))
    await add_task(session_maker, other_id, "Foreign")

    titles = {item["title"] for item in await run(client, headers, script, "get_tasks")}
    assert titles == {"Overdue", "Soon", "Later"}
    assert [item["id"] for item in await run(client, headers, script, "get_tasks", filter="overdue")] == [str(overdue)]
    assert [item["id"] for item in await run(client, headers, script, "get_tasks", filter="upcoming")] == [str(soon)]


async def test_update_task_marks_done_and_keeps_other_fields(client, session_maker, script):
    user_id, headers = await login(client)
    task_id = await add_task(session_maker, user_id, "Keep", priority="high")

    task = await run(client, headers, script, "update_task", task_id=str(task_id), status="done")
    assert task["status"] == "done" and task["title"] == "Keep" and task["priority"] == "high"


async def test_update_task_cannot_touch_other_users_task(client, session_maker, script):
    other_id, _ = await login(client, OTHER)
    task_id = await add_task(session_maker, other_id, "Foreign")
    _, headers = await login(client)

    assert await run(client, headers, script, "update_task", task_id=str(task_id), status="done") == "Task not found."
    assert await run(client, headers, script, "update_task", task_id="bad", status="done") == "Task not found."
    async with session_maker() as db:
        assert (await db.get(Task, task_id)).status == "todo"


async def test_extract_tasks_returns_suggestions_only(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    script.llm.reply = '{"tasks": [{"title": "Send report", "priority": "high", "due_date": "2030-01-15"}]}'

    [suggestion] = await run(client, headers, script, "extract_tasks", email_id=str(email_id))
    assert suggestion["title"] == "Send report"
    async with session_maker() as db:
        assert (await db.execute(select(Task))).first() is None


async def test_extract_tasks_from_other_users_email_is_not_found(client, session_maker, script):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)

    assert await run(client, headers, script, "extract_tasks", email_id=str(email_id)) == "Email not found."
    assert script.llm.calls == 0


async def test_find_followups_returns_only_own(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    now = datetime.now(UTC)
    mine = await followup_data.add_email(session_maker, await followup_data.add_account(session_maker, user_id), "a", now=now)
    await followup_data.add_email(session_maker, await followup_data.add_account(session_maker, other_id, "o@gmail.com"), "b", now=now)

    items = await run(client, headers, script, "find_followups")
    assert [item["email_id"] for item in items] == [str(mine)]
