import json

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from sqlalchemy import select

from app.agent.agent import build_agent
from app.api.routes.agent import agent_dependency
from app.main import app
from app.models import Conversation
from tests.test_classification_routes import OTHER, add_email, login


class StreamScript:
    def __init__(self):
        self.error = None

    async def __call__(self, messages, info):
        if self.error:
            raise self.error
        if any(isinstance(part, ToolReturnPart) for message in messages for part in message.parts):
            yield "Found "
            yield "it."
        else:
            yield {0: DeltaToolCall(name="search_emails", json_args='{"query": "report"}', tool_call_id="c1")}


@pytest.fixture
def stream():
    fake = StreamScript()
    agent = build_agent(FunctionModel(stream_function=fake))
    app.dependency_overrides[agent_dependency] = lambda: agent
    yield fake
    app.dependency_overrides.pop(agent_dependency, None)


def parse(text):
    events = []
    for block in text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


async def send(client, headers, message="Find the report", conversation_id=None):
    body = {"message": message}
    if conversation_id:
        body["conversation_id"] = conversation_id
    response = await client.post("/api/agent/chat/stream", headers=headers, json=body)
    return response


async def test_stream_sends_tool_events_text_and_done(client, session_maker, stream):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await send(client, headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse(response.text)
    names = [name for name, _ in events]
    assert names == ["tool_call", "tool_result", "text", "text", "done"]
    assert events[0][1]["name"] == "search_emails" and json.loads(events[0][1]["args"]) == {"query": "report"}
    assert str(email_id) in events[1][1]["content"]
    assert "".join(data["delta"] for name, data in events if name == "text") == "Found it."
    done = events[-1][1]
    assert done["reply"] == "Found it." and done["approvals"] == []

    conversations = (await client.get("/api/agent/conversations", headers=headers)).json()
    assert [item["id"] for item in conversations] == [done["conversation_id"]]
    messages = (await client.get(f"/api/agent/conversations/{done['conversation_id']}/messages", headers=headers)).json()
    assert [(m["role"], m["tool_name"]) for m in messages] == [
        ("user", None),
        ("tool_call", "search_emails"),
        ("tool", "search_emails"),
        ("assistant", None),
    ]
    assert messages[0]["content"] == "Find the report" and messages[-1]["content"] == "Found it."


async def test_stream_error_is_reported_and_nothing_saved(client, session_maker, stream):
    _, headers = await login(client)
    stream.error = ModelHTTPError(429, "model")

    response = await send(client, headers)
    assert response.status_code == 200
    assert parse(response.text) == [("error", {"status": 429, "detail": "LLM rate limit reached, try again later"})]
    async with session_maker() as db:
        assert (await db.execute(select(Conversation))).first() is None


async def test_stream_continues_conversation(client, stream):
    _, headers = await login(client)
    first = parse((await send(client, headers)).text)[-1][1]
    second = parse((await send(client, headers, "Again", first["conversation_id"])).text)[-1][1]
    assert second["conversation_id"] == first["conversation_id"]
    messages = (await client.get(f"/api/agent/conversations/{first['conversation_id']}/messages", headers=headers)).json()
    assert [m["content"] for m in messages if m["role"] == "user"] == ["Find the report", "Again"]


async def test_other_users_conversations_are_hidden(client, stream):
    _, other_headers = await login(client, OTHER)
    other = parse((await send(client, other_headers)).text)[-1][1]
    _, headers = await login(client)

    assert (await client.get("/api/agent/conversations", headers=headers)).json() == []
    assert (await client.get(f"/api/agent/conversations/{other['conversation_id']}/messages", headers=headers)).status_code == 404
    assert (await send(client, headers, "Hi", other["conversation_id"])).status_code == 404


async def test_stream_requires_auth(client):
    assert (await client.post("/api/agent/chat/stream", json={"message": "Hi"})).status_code == 401
    assert (await client.get("/api/agent/conversations")).status_code == 401
