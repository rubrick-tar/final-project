from datetime import datetime, timedelta, timezone

from tests.test_classification_routes import OTHER, login
from tests.test_emails import add_account, add_category, add_email

NOW = datetime.now(timezone.utc)


async def make_task(client, headers, **fields):
    response = await client.post("/api/tasks", headers=headers, json={"title": "Task", **fields})
    assert response.status_code == 201, response.text


async def test_task_stats_are_zero_for_a_new_user(client):
    _, headers = await login(client)

    response = await client.get("/api/analytics/tasks", headers=headers)

    assert response.json() == {
        "total": 0,
        "overdue": 0,
        "by_status": {"todo": 0, "in_progress": 0, "done": 0},
        "by_priority": {"low": 0, "medium": 0, "high": 0},
    }


async def test_task_stats_count_status_priority_and_overdue(client):
    _, headers = await login(client)
    past = (NOW - timedelta(days=3)).isoformat()
    future = (NOW + timedelta(days=3)).isoformat()
    await make_task(client, headers, priority="high", due_date=past)
    await make_task(client, headers, status="in_progress", due_date=future)
    await make_task(client, headers, status="done", priority="low", due_date=past)
    await make_task(client, headers)

    stats = (await client.get("/api/analytics/tasks", headers=headers)).json()

    assert stats["total"] == 4
    assert stats["overdue"] == 1
    assert stats["by_status"] == {"todo": 2, "in_progress": 1, "done": 1}
    assert stats["by_priority"] == {"low": 1, "medium": 2, "high": 1}


async def test_task_stats_ignore_other_users(client):
    _, headers = await login(client)
    _, other = await login(client, OTHER)
    await make_task(client, other)

    assert (await client.get("/api/analytics/tasks", headers=headers)).json()["total"] == 0


async def test_email_stats_count_inbox_spam_and_classification(client, session_maker):
    user_id, headers = await login(client)
    account = await add_account(session_maker, user_id)
    work = await add_email(session_maker, account, "m1", received_at=NOW - timedelta(days=1))
    await add_email(session_maker, account, "m2", received_at=NOW - timedelta(days=60), is_read=True)
    await add_email(session_maker, account, "m3", is_spam=True)
    await add_category(session_maker, work, "Work", "High")

    stats = (await client.get("/api/analytics/emails", headers=headers)).json()

    assert stats["total"] == 2
    assert stats["unread"] == 1
    assert stats["spam"] == 1
    assert stats["unclassified"] == 1
    assert stats["last_30_days"] == 1
    assert stats["by_category"]["Work"] == 1 and stats["by_category"]["Other"] == 0
    assert stats["by_priority"] == {"High": 1, "Medium": 0, "Low": 0}


async def test_email_stats_exclude_spam_from_categories_and_other_users(client, session_maker):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    account = await add_account(session_maker, user_id)
    other_account = await add_account(session_maker, other_id, "other@gmail.com")
    spam = await add_email(session_maker, account, "m1", is_spam=True)
    await add_category(session_maker, spam, "Finance", "Low")
    foreign = await add_email(session_maker, other_account, "m2")
    await add_category(session_maker, foreign, "Work", "High")

    stats = (await client.get("/api/analytics/emails", headers=headers)).json()

    assert stats["total"] == 0 and stats["spam"] == 1
    assert sum(stats["by_category"].values()) == 0
    assert sum(stats["by_priority"].values()) == 0


async def test_analytics_require_auth(client):
    assert (await client.get("/api/analytics/tasks")).status_code == 401
    assert (await client.get("/api/analytics/emails")).status_code == 401
