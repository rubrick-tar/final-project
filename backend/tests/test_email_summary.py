from uuid import uuid4

import pytest

from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMRateLimitError
from app.main import app
from app.services.email_summary import MAX_SUMMARY_CHARS
from tests.test_classification_routes import OTHER, FakeLLM, add_email, login


@pytest.fixture
def llm():
    fake = FakeLLM(reply="  Boss wants the report today.  ")
    app.dependency_overrides[get_llm_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm_provider, None)


async def test_summary_is_saved_and_reused(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/summary", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"summary": "Boss wants the report today."}

    again = await client.post(f"/api/emails/{email_id}/summary", headers=headers)
    assert again.json() == {"summary": "Boss wants the report today."}
    assert llm.calls == 1
    detail = (await client.get(f"/api/emails/{email_id}", headers=headers)).json()
    assert detail["summary"] == "Boss wants the report today."


async def test_summary_is_truncated(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply = "s" * (MAX_SUMMARY_CHARS + 50)

    response = await client.post(f"/api/emails/{email_id}/summary", headers=headers)
    assert len(response.json()["summary"]) == MAX_SUMMARY_CHARS


@pytest.mark.parametrize(("reply", "error", "code"), [("   ", None, 502), ("x", LLMRateLimitError("x"), 429), ("x", LLMError("x"), 502)])
async def test_summary_errors_are_not_saved(client, session_maker, llm, reply, error, code):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply, llm.error = reply, error

    response = await client.post(f"/api/emails/{email_id}/summary", headers=headers)
    assert response.status_code == code
    detail = (await client.get(f"/api/emails/{email_id}", headers=headers)).json()
    assert detail["summary"] is None


async def test_cannot_summarize_other_users_email(client, session_maker, llm):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)

    assert (await client.post(f"/api/emails/{email_id}/summary", headers=headers)).status_code == 404
    assert llm.calls == 0


async def test_summary_requires_auth(client, llm):
    assert (await client.post(f"/api/emails/{uuid4()}/summary")).status_code == 401
