from uuid import uuid4

import pytest

from app.llm.client import get_llm_provider
from app.llm.provider import LLMRateLimitError
from app.main import app
from app.services.email_reply import MAX_REPLY_CHARS
from tests.test_classification_routes import OTHER, FakeLLM, add_email, login


class RecordingLLM(FakeLLM):
    async def complete(self, messages):
        self.messages = messages
        return await super().complete(messages)


@pytest.fixture
def llm():
    fake = RecordingLLM(reply="  Thanks, I will send it today.  ")
    app.dependency_overrides[get_llm_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm_provider, None)


@pytest.mark.parametrize(("body", "style"), [({}, "neutral"), ({"style": "formal"}, "formal"), ({"style": "friendly"}, "friendly")])
async def test_reply_uses_requested_style(client, session_maker, llm, body, style):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/reply", headers=headers, json=body)
    assert response.status_code == 200
    assert response.json() == {"reply": "Thanks, I will send it today."}
    system, user = llm.messages
    assert f"Tone: {style}." in system.content
    assert user.content.startswith("<email>") and "Subject: Report" in user.content


async def test_reply_is_truncated(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply = "r" * (MAX_REPLY_CHARS + 10)

    response = await client.post(f"/api/emails/{email_id}/reply", headers=headers, json={})
    assert len(response.json()["reply"]) == MAX_REPLY_CHARS


async def test_reply_rejects_unknown_style(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    response = await client.post(f"/api/emails/{email_id}/reply", headers=headers, json={"style": "rude"})
    assert response.status_code == 422
    assert llm.calls == 0


@pytest.mark.parametrize(("reply", "error", "code"), [(" ", None, 502), ("x", LLMRateLimitError("x"), 429)])
async def test_reply_llm_errors(client, session_maker, llm, reply, error, code):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.reply, llm.error = reply, error
    response = await client.post(f"/api/emails/{email_id}/reply", headers=headers, json={})
    assert response.status_code == code


async def test_cannot_reply_to_other_users_email(client, session_maker, llm):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)
    assert (await client.post(f"/api/emails/{email_id}/reply", headers=headers, json={})).status_code == 404
    assert llm.calls == 0


async def test_reply_requires_auth(client, llm):
    assert (await client.post(f"/api/emails/{uuid4()}/reply", json={})).status_code == 401


async def test_reply_without_case_uses_plain_prompt(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    await client.post(f"/api/emails/{email_id}/reply", headers=headers, json={})

    system, user = llm.messages
    assert "warranty" not in system.content and "Case context" not in user.content
