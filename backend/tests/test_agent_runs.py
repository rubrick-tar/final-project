from pydantic_ai.exceptions import ModelHTTPError
from sqlalchemy import select

from app.models import AgentRun
from tests.test_agent_chat import chat, script
from tests.test_agent_stream import send, stream
from tests.test_classification_routes import add_email, login

__all__ = ["script", "stream"]


async def runs(session_maker):
    async with session_maker() as db:
        return list((await db.execute(select(AgentRun).order_by(AgentRun.created_at))).scalars())


async def test_successful_stream_is_recorded_without_email_content(client, session_maker, stream):
    user_id, headers = await login(client)
    await add_email(session_maker, user_id)

    response = await send(client, headers)
    assert response.status_code == 200

    [run] = await runs(session_maker)
    assert run.user_id == user_id and run.status == "success" and run.error is None
    assert str(run.conversation_id) in response.text
    assert run.model.startswith("function:")
    assert run.tool_calls == ["search_emails"]
    assert run.user_request == "Find the report"
    assert run.duration_ms >= 0 and run.finished_at is not None
    assert run.input_tokens is not None and run.output_tokens is not None
    assert "Send it" not in str(run.__dict__)


async def test_failed_new_chat_is_recorded_without_conversation(client, session_maker, script):
    user_id, headers = await login(client)
    script.error = ModelHTTPError(429, "model", body={"secret": "provider body"})

    assert (await chat(client, headers)).status_code == 429

    [run] = await runs(session_maker)
    assert run.user_id == user_id and run.status == "error" and run.conversation_id is None
    assert run.error == "ModelHTTPError: LLM rate limit or quota exceeded"
    assert run.tool_calls is None


async def test_failure_in_existing_conversation_keeps_its_id(client, session_maker, script):
    _, headers = await login(client)
    conversation_id = (await chat(client, headers)).json()["conversation_id"]
    script.error = ModelHTTPError(500, "model")

    assert (await chat(client, headers, conversation_id=conversation_id)).status_code == 503

    ok, failed = await runs(session_maker)
    assert ok.status == "success" and failed.status == "error"
    assert str(failed.conversation_id) == conversation_id


async def test_long_request_is_truncated(client, session_maker, script):
    _, headers = await login(client)
    assert (await chat(client, headers, message="x" * 1000)).status_code == 200
    [run] = await runs(session_maker)
    assert len(run.user_request) == 200


async def test_failed_stream_is_recorded(client, session_maker, stream):
    _, headers = await login(client)
    stream.error = ModelHTTPError(429, "model")

    response = await send(client, headers)
    assert "event: error" in response.text

    [run] = await runs(session_maker)
    assert run.status == "error" and run.conversation_id is None
