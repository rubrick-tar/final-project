import pytest

from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMRateLimitError
from app.main import app
from app.services.task_extraction import MAX_SUGGESTIONS, parse_suggestions
from tests.test_classification_routes import OTHER, FakeLLM, add_email, login

REPLY = (
    '{"tasks": [{"title": " Send the report ", "description": null, "priority": "high", "due_date": "2030-01-15"},'
    ' {"title": "Book room", "priority": "medium", "due_date": "2030-01-16T10:00:00+02:00"}]}'
)


@pytest.fixture
def llm():
    fake = FakeLLM(reply=REPLY)
    app.dependency_overrides[get_llm_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm_provider, None)


async def test_extract_returns_suggestions_without_creating_tasks(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)
    assert response.status_code == 200
    first, second = response.json()["suggestions"]
    assert first["title"] == "Send the report" and first["priority"] == "high"
    assert first["due_date"].startswith("2030-01-15T00:00:00")
    assert second["due_date"].startswith("2030-01-16T10:00:00")
    assert (await client.get("/api/tasks", headers=headers)).json() == []


async def test_suggestion_becomes_task_linked_to_email(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    suggestion = (await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)).json()["suggestions"][0]

    created = await client.post("/api/tasks", headers=headers, json={**suggestion, "source_email_id": str(email_id)})
    assert created.status_code == 201
    assert created.json()["source_email_id"] == str(email_id)
    assert created.json()["title"] == "Send the report"


async def test_invalid_items_are_skipped_and_list_is_capped(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    items = ['{"title": ""}', '{"title": "x", "priority": "urgent"}', '"text"'] + [f'{{"title": "T{i}"}}' for i in range(9)]
    llm.reply = '```json\n{"tasks": [' + ",".join(items) + "]}\n```"

    suggestions = (await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)).json()["suggestions"]
    assert [item["title"] for item in suggestions] == [f"T{i}" for i in range(MAX_SUGGESTIONS)]


async def test_empty_list_is_valid(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply = '{"tasks": []}'

    response = await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)
    assert response.json() == {"suggestions": []}


@pytest.mark.parametrize(
    ("reply", "error", "code"),
    [("no json", None, 502), ('{"tasks": "x"}', None, 502), ('{"other": 1}', None, 502), ("x", LLMRateLimitError("x"), 429), ("x", LLMError("x"), 502)],
)
async def test_extract_errors(client, session_maker, llm, reply, error, code):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply, llm.error = reply, error

    response = await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)
    assert response.status_code == code


async def test_cannot_extract_from_other_users_email(client, session_maker, llm):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)

    response = await client.post(f"/api/emails/{email_id}/extract-tasks", headers=headers)
    assert response.status_code == 404
    assert llm.calls == 0


async def test_extract_requires_auth(client):
    response = await client.post("/api/emails/00000000-0000-0000-0000-000000000000/extract-tasks")
    assert response.status_code == 401


def test_description_keeps_steps_on_separate_lines():
    reply = '{"tasks": [{"title": "Prepare slides", "description": "Boss needs slides.\\n1. Collect numbers\\n2. Draft slides"}]}'
    [suggestion] = parse_suggestions(reply)
    assert suggestion.description == "Boss needs slides.\n1. Collect numbers\n2. Draft slides"
