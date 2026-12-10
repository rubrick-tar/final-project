from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from tests.test_classification_routes import OTHER, add_email, login


def days(count):
    return (datetime.now(timezone.utc) + timedelta(days=count)).isoformat()


async def create(client, headers, **fields):
    response = await client.post("/api/tasks", headers=headers, json={"title": "Task", **fields})
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_applies_defaults_and_trims_title(client):
    _, headers = await login(client)
    task = await create(client, headers, title="  Send report  ")
    assert (task["title"], task["priority"], task["status"]) == ("Send report", "medium", "todo")
    assert task["description"] is None and task["due_date"] is None and task["source_email_id"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": "   "},
        {"title": "x" * 256},
        {"title": "T", "priority": "urgent"},
        {"title": "T", "status": "blocked"},
        {"title": "T", "due_date": "tomorrow"},
    ],
)
async def test_create_validates_input(client, body):
    _, headers = await login(client)
    assert (await client.post("/api/tasks", headers=headers, json=body)).status_code == 422


async def test_get_update_and_delete(client):
    _, headers = await login(client)
    task = await create(client, headers, description="Old")

    assert (await client.get(f"/api/tasks/{task['id']}", headers=headers)).json()["title"] == "Task"

    updated = await client.patch(
        f"/api/tasks/{task['id']}", headers=headers, json={"status": "done", "description": None, "due_date": days(2)}
    )
    body = updated.json()
    assert (body["status"], body["title"], body["description"]) == ("done", "Task", None)
    assert body["due_date"] is not None

    cleared = await client.patch(f"/api/tasks/{task['id']}", headers=headers, json={"due_date": None})
    assert cleared.json()["due_date"] is None

    assert (await client.delete(f"/api/tasks/{task['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/tasks/{task['id']}", headers=headers)).status_code == 404
    assert (await client.delete(f"/api/tasks/{task['id']}", headers=headers)).status_code == 404


@pytest.mark.parametrize("body", [{"title": None}, {"priority": None}, {"status": None}, {"title": ""}, {"status": "x"}])
async def test_update_rejects_null_and_invalid_values(client, body):
    _, headers = await login(client)
    task = await create(client, headers)
    assert (await client.patch(f"/api/tasks/{task['id']}", headers=headers, json=body)).status_code == 422


async def test_list_filters_by_status_and_priority(client):
    _, headers = await login(client)
    await create(client, headers, title="A", status="todo", priority="high")
    await create(client, headers, title="B", status="done", priority="high")
    await create(client, headers, title="C", status="todo", priority="low")

    async def titles(**params):
        response = await client.get("/api/tasks", headers=headers, params=params)
        return sorted(task["title"] for task in response.json())

    assert await titles() == ["A", "B", "C"]
    assert await titles(status="todo") == ["A", "C"]
    assert await titles(priority="high") == ["A", "B"]
    assert await titles(status="todo", priority="high") == ["A"]
    assert (await client.get("/api/tasks", headers=headers, params={"status": "x"})).status_code == 422


async def test_list_orders_by_due_date_with_undated_last_and_paginates(client):
    _, headers = await login(client)
    await create(client, headers, title="none")
    await create(client, headers, title="later", due_date=days(5))
    await create(client, headers, title="soon", due_date=days(1))

    order = [task["title"] for task in (await client.get("/api/tasks", headers=headers)).json()]
    assert order == ["soon", "later", "none"]
    page = await client.get("/api/tasks", headers=headers, params={"limit": 1, "offset": 1})
    assert [task["title"] for task in page.json()] == ["later"]
    assert (await client.get("/api/tasks", headers=headers, params={"limit": 0})).status_code == 422


async def test_overdue_and_upcoming_skip_done_and_undated(client):
    _, headers = await login(client)
    await create(client, headers, title="late", due_date=days(-2))
    await create(client, headers, title="late done", due_date=days(-2), status="done")
    await create(client, headers, title="soon", due_date=days(3))
    await create(client, headers, title="soon done", due_date=days(3), status="done")
    await create(client, headers, title="far", due_date=days(30))
    await create(client, headers, title="undated")

    overdue = await client.get("/api/tasks/overdue", headers=headers)
    assert [task["title"] for task in overdue.json()] == ["late"]
    upcoming = await client.get("/api/tasks/upcoming", headers=headers)
    assert [task["title"] for task in upcoming.json()] == ["soon"]
    wide = await client.get("/api/tasks/upcoming", headers=headers, params={"days": 60})
    assert [task["title"] for task in wide.json()] == ["soon", "far"]
    assert (await client.get("/api/tasks/upcoming", headers=headers, params={"days": 0})).status_code == 422


async def test_task_can_link_to_own_email(client, session_maker):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    task = await create(client, headers, source_email_id=str(email_id))
    assert task["source_email_id"] == str(email_id)


async def test_task_cannot_link_to_other_users_or_unknown_email(client, session_maker):
    other_id, _ = await login(client, OTHER)
    foreign = await add_email(session_maker, other_id)
    _, headers = await login(client)
    for email_id in (foreign, uuid4()):
        response = await client.post("/api/tasks", headers=headers, json={"title": "T", "source_email_id": str(email_id)})
        assert response.status_code == 404


async def test_tasks_are_isolated_between_users(client):
    _, other_headers = await login(client, OTHER)
    foreign = await create(client, other_headers, title="Foreign", due_date=days(-1))
    _, headers = await login(client)

    assert (await client.get("/api/tasks", headers=headers)).json() == []
    assert (await client.get("/api/tasks/overdue", headers=headers)).json() == []
    assert (await client.get(f"/api/tasks/{foreign['id']}", headers=headers)).status_code == 404
    assert (await client.patch(f"/api/tasks/{foreign['id']}", headers=headers, json={"status": "done"})).status_code == 404
    assert (await client.delete(f"/api/tasks/{foreign['id']}", headers=headers)).status_code == 404
    still_there = await client.get(f"/api/tasks/{foreign['id']}", headers=other_headers)
    assert still_there.json()["status"] == "todo"


async def test_tasks_require_auth(client):
    assert (await client.get("/api/tasks")).status_code == 401
    assert (await client.get("/api/tasks/overdue")).status_code == 401
    assert (await client.post("/api/tasks", json={"title": "T"})).status_code == 401
    assert (await client.patch(f"/api/tasks/{uuid4()}", json={"status": "done"})).status_code == 401
    assert (await client.delete(f"/api/tasks/{uuid4()}")).status_code == 401
