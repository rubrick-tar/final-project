import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import select

from app.agent.agent import build_agent
from app.api.routes.agent import agent_dependency
from app.llm.client import get_llm_provider
from app.main import app
from app.models import ActionApproval, Email
from tests.test_classification_routes import OTHER, FakeLLM, add_email, login


class ToolScript:
    def __init__(self):
        self.tool = ""
        self.args = {}
        self.results = []

    async def __call__(self, messages, info):
        returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
        if returns:
            self.results.append(returns[0].content)
            return ModelResponse(parts=[TextPart(content="done")])
        return ModelResponse(parts=[ToolCallPart(self.tool, json.dumps(self.args))])


@pytest.fixture
def script():
    fake = ToolScript()
    agent = build_agent(FunctionModel(fake))
    llm = FakeLLM(reply="Short summary.")
    app.dependency_overrides[agent_dependency] = lambda: agent
    app.dependency_overrides[get_llm_provider] = lambda: llm
    fake.llm = llm
    yield fake
    app.dependency_overrides.pop(agent_dependency, None)
    app.dependency_overrides.pop(get_llm_provider, None)


async def run(client, headers, script, tool, **args):
    script.tool, script.args = tool, args
    response = await client.post("/api/agent/chat", headers=headers, json={"message": "go"})
    assert response.status_code == 200, response.text
    return script.results[-1]


async def test_search_lists_latest_and_filters_own_emails(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    first = await add_email(session_maker, user_id, "m1", received_day=1)
    second = await add_email(session_maker, user_id, "m2", received_day=2)
    await add_email(session_maker, other_id, "m3", received_day=3)

    latest = await run(client, headers, script, "search_emails")
    assert [item["id"] for item in latest] == [str(second), str(first)]

    assert await run(client, headers, script, "search_emails", query="nothing-like-this") == []
    assert len(await run(client, headers, script, "search_emails", query="boss", limit=1)) == 1


async def test_details_wrap_content_as_untrusted(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    details = await run(client, headers, script, "get_email_details", email_id=str(email_id))
    assert details["content"].startswith("<email>") and "Send it" in details["content"]


@pytest.mark.parametrize("tool", ["get_email_details", "summarize_email", "generate_reply", "save_email_draft"])
async def test_tools_cannot_reach_other_users_email(client, session_maker, script, tool):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)
    args = {"email_id": str(email_id)}
    if tool == "save_email_draft":
        args["body"] = "Hi"

    assert await run(client, headers, script, tool, **args) == "Email not found."
    assert script.llm.calls == 0


async def test_invalid_id_is_not_found(client, script):
    _, headers = await login(client)
    assert await run(client, headers, script, "get_email_details", email_id="not-a-uuid") == "Email not found."


async def test_summarize_and_reply_use_llm(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    assert await run(client, headers, script, "summarize_email", email_id=str(email_id)) == "Short summary."
    script.llm.reply = "Thanks, will do."
    assert await run(client, headers, script, "generate_reply", email_id=str(email_id), style="formal") == "Thanks, will do."
    async with session_maker() as db:
        assert (await db.get(Email, email_id)).summary == "Short summary."


async def test_save_draft_only_creates_pending_approval(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    result = await run(client, headers, script, "save_email_draft", email_id=str(email_id), body="  Sure.  ")
    assert result["status"] == "pending_approval"
    async with session_maker() as db:
        approval = (await db.execute(select(ActionApproval))).scalar_one()
    assert str(approval.id) == result["approval_id"]
    assert approval.user_id == user_id and approval.status == "pending"
    assert approval.tool_name == "save_email_draft"
    assert approval.arguments == {"email_id": str(email_id), "body": "Sure."}


async def test_save_draft_rejects_empty_body(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    result = await run(client, headers, script, "save_email_draft", email_id=str(email_id), body="  ")
    assert "characters" in result
    async with session_maker() as db:
        assert (await db.execute(select(ActionApproval))).first() is None


async def mark_spam(session_maker, email_id):
    async with session_maker() as db:
        (await db.get(Email, email_id)).is_spam = True
        await db.commit()


async def test_agent_does_not_see_spam(client, session_maker, script):
    user_id, headers = await login(client)
    normal = await add_email(session_maker, user_id, "m1", received_day=1)
    junk = await add_email(session_maker, user_id, "m2", received_day=2)
    await mark_spam(session_maker, junk)

    assert [item["id"] for item in await run(client, headers, script, "search_emails")] == [str(normal)]
    for tool in ("get_email_details", "summarize_email", "generate_reply", "extract_tasks"):
        assert await run(client, headers, script, tool, email_id=str(junk)) == "Email not found."
    assert script.llm.calls == 0


async def test_agent_sees_email_again_after_it_is_marked_not_spam(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    await mark_spam(session_maker, email_id)
    assert await run(client, headers, script, "get_email_details", email_id=str(email_id)) == "Email not found."

    response = await client.patch(f"/api/emails/{email_id}/spam", headers=headers, json={"is_spam": False})

    assert response.status_code == 200
    details = await run(client, headers, script, "get_email_details", email_id=str(email_id))
    assert details["content"].startswith("<email>")
