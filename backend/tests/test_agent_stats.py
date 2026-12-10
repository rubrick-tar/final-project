from app.models import AgentRun
from tests.test_classification_routes import OTHER, login


async def add_runs(session_maker, user_id, *runs):
    async with session_maker() as db:
        db.add_all(AgentRun(user_id=user_id, user_request="hi", status=s, duration_ms=d) for s, d in runs)
        await db.commit()


async def test_stats_are_empty_without_runs(client):
    _, headers = await login(client)
    response = await client.get("/api/analytics/agent", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"runs": 0, "errors": 0, "error_rate": 0.0, "avg_duration_ms": None}


async def test_stats_count_only_own_runs(client, session_maker):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_runs(session_maker, user_id, ("success", 1000), ("success", 2000), ("error", 3001))
    await add_runs(session_maker, other_id, ("error", 90000))

    response = await client.get("/api/analytics/agent", headers=headers)
    assert response.json() == {"runs": 3, "errors": 1, "error_rate": 0.333, "avg_duration_ms": 2000}


async def test_stats_require_auth(client):
    assert (await client.get("/api/analytics/agent")).status_code == 401
