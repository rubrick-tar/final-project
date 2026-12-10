import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import select

from app.agent.agent import build_agent
from app.api.routes.agent import agent_dependency
from app.main import app
from app.models import AgentMessage, Conversation
from app.services.agent_chat import AGENT_LIMITS
from tests.test_classification_routes import OTHER, login


class Script:
    def __init__(self):
        self.calls = []
        self.error = None

    async def __call__(self, messages, info):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return ModelResponse(parts=[TextPart(content=f"Answer {len(self.calls)}")])


@pytest.fixture
def script():
    fake = Script()
    agent = build_agent(FunctionModel(fake))
    app.dependency_overrides[agent_dependency] = lambda: agent
    yield fake
    app.dependency_overrides.pop(agent_dependency, None)


async def chat(client, headers, message="Hello", conversation_id=None):
    body = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return await client.post("/api/agent/chat", headers=headers, json=body)


async def test_chat_creates_and_stores_conversation(client, session_maker, script):
    user_id, headers = await login(client)

    response = await chat(client, headers, "  What is new?  ")
    assert response.status_code == 200
    assert response.json()["reply"] == "Answer 1"

    async with session_maker() as db:
        conversation = (await db.execute(select(Conversation))).scalar_one()
        messages = (await db.execute(select(AgentMessage).order_by(AgentMessage.created_at, AgentMessage.role.desc()))).scalars().all()
    assert str(conversation.id) == response.json()["conversation_id"]
    assert conversation.user_id == user_id and conversation.title == "What is new?"
    assert sorted((m.role, m.content) for m in messages) == [("assistant", "Answer 1"), ("user", "What is new?")]
    assert all(m.user_id == user_id for m in messages)


async def test_chat_continues_with_history(client, script):
    _, headers = await login(client)
    first = (await chat(client, headers, "One")).json()

    second = await chat(client, headers, "Two", first["conversation_id"])
    assert second.json()["conversation_id"] == first["conversation_id"]
    text = repr(script.calls[1])
    assert "One" in text and "Answer 1" in text and "Two" in text


async def test_system_prompt_marks_email_content_as_untrusted(client, script):
    _, headers = await login(client)
    await chat(client, headers)
    request = script.calls[0][0]
    assert "untrusted" in request.instructions and "never send an email" in request.instructions.lower()


async def test_cannot_continue_other_users_conversation(client, session_maker, script):
    _, other_headers = await login(client, OTHER)
    other = (await chat(client, other_headers, "Secret")).json()
    _, headers = await login(client)

    response = await chat(client, headers, "Hi", other["conversation_id"])
    assert response.status_code == 404
    assert len(script.calls) == 1


@pytest.mark.parametrize("body", [{}, {"message": "   "}, {"message": "x" * 4001}, {"message": "hi", "conversation_id": "nope"}])
async def test_chat_validates_input(client, script, body):
    _, headers = await login(client)
    response = await client.post("/api/agent/chat", headers=headers, json=body)
    assert response.status_code == 422


@pytest.mark.parametrize(("status", "code"), [(429, 429), (500, 503), (400, 502)])
async def test_model_errors_are_mapped_and_nothing_is_saved(client, session_maker, script, status, code):
    _, headers = await login(client)
    script.error = ModelHTTPError(status, "model")

    response = await chat(client, headers)
    assert response.status_code == code
    async with session_maker() as db:
        assert (await db.execute(select(Conversation))).first() is None


async def test_endless_tool_loop_is_stopped_by_step_limit(client, session_maker):
    calls = []

    async def loop(messages, info):
        calls.append(messages)
        return ModelResponse(parts=[ToolCallPart("search_emails", {"query": "x"}, tool_call_id=f"c{len(calls)}")])

    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(loop))
    try:
        _, headers = await login(client)
        response = await chat(client, headers)
    finally:
        app.dependency_overrides.pop(agent_dependency, None)

    assert response.status_code == 422
    assert "too many steps" in response.json()["detail"]
    assert len(calls) <= AGENT_LIMITS.request_limit
    async with session_maker() as db:
        assert (await db.execute(select(Conversation))).first() is None


async def test_delete_conversation_removes_it_with_messages(client, session_maker, script):
    _, headers = await login(client)
    _, other_headers = await login(client, OTHER)
    conversation_id = (await chat(client, headers)).json()["conversation_id"]

    foreign = await client.delete(f"/api/agent/conversations/{conversation_id}", headers=other_headers)
    assert foreign.status_code == 404

    response = await client.delete(f"/api/agent/conversations/{conversation_id}", headers=headers)
    assert response.status_code == 204
    assert (await client.get("/api/agent/conversations", headers=headers)).json() == []
    async with session_maker() as db:
        assert (await db.execute(select(AgentMessage))).first() is None

    again = await client.delete(f"/api/agent/conversations/{conversation_id}", headers=headers)
    assert again.status_code == 404


async def test_chat_requires_auth(client):
    response = await client.post("/api/agent/chat", json={"message": "Hi"})
    assert response.status_code == 401


async def test_chat_is_unavailable_without_llm_config(client, monkeypatch):
    from app.agent import agent as agent_module

    agent_module.get_agent.cache_clear()
    monkeypatch.setenv("LLM_API_KEY", "")
    agent_module.get_settings.cache_clear()
    _, headers = await login(client)
    response = await chat(client, headers)
    agent_module.get_settings.cache_clear()
    assert response.status_code == 503
