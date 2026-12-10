import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import select

from app.agent.agent import build_agent
from app.api.routes.agent import agent_dependency
from app.llm.client import get_llm_provider
from app.main import app
from app.models import Task
from tests.test_classification_routes import OTHER, FakeLLM, add_email, login

EXTRACTED = json.dumps(
    {
        "tasks": [
            {"title": "Send quarterly report", "priority": "high", "due_date": "2030-01-15"},
            {"title": "Book meeting room", "priority": "medium"},
        ]
    }
)


def last_result(messages):
    returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
    return returns[0] if returns else None


async def plan_tasks_from_emails(messages, info):
    result = last_result(messages)
    if result is None:
        return ModelResponse(parts=[ToolCallPart("search_emails", {"query": "Report"})])
    if result.tool_name == "search_emails":
        email_id = result.content[0]["id"]
        return ModelResponse(parts=[ToolCallPart("extract_tasks", {"email_id": email_id})])
    if result.tool_name == "extract_tasks":
        email_id = json.loads(messages[-2].parts[0].args_as_json_str())["email_id"]
        tasks = [
            {
                "title": item["title"],
                "priority": item["priority"],
                "due_date": (item["due_date"] or "")[:10] or None,
                "source_email_id": email_id,
            }
            for item in result.content
        ]
        return ModelResponse(parts=[ToolCallPart("create_task", {"tasks": tasks})])
    return ModelResponse(parts=[TextPart(content="I found 2 tasks. Please approve adding them.")])


@pytest.fixture
def scenario():
    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(plan_tasks_from_emails))
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(reply=EXTRACTED)
    yield
    app.dependency_overrides.pop(agent_dependency, None)
    app.dependency_overrides.pop(get_llm_provider, None)


async def test_find_tasks_in_emails_and_add_them_after_approval(client, session_maker, scenario):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_email(session_maker, other_id, "foreign")
    email_id = await add_email(session_maker, user_id)

    response = await client.post(
        "/api/agent/chat", headers=headers, json={"message": "Find emails with tasks and add them to my tasks"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply"] == "I found 2 tasks. Please approve adding them."
    [approval] = body["approvals"]
    assert approval["tool_name"] == "create_task" and approval["status"] == "pending"
    async with session_maker() as db:
        assert (await db.execute(select(Task))).first() is None

    messages = (await client.get(f"/api/agent/conversations/{body['conversation_id']}/messages", headers=headers)).json()
    assert [m["tool_name"] for m in messages if m["role"] == "tool_call"] == [
        "search_emails",
        "extract_tasks",
        "create_task",
    ]

    approved = await client.post(f"/api/agent/approvals/{approval['id']}/approve", headers=headers)
    assert approved.status_code == 200
    async with session_maker() as db:
        tasks = {task.title: task for task in (await db.execute(select(Task))).scalars()}
    assert set(tasks) == {"Send quarterly report", "Book meeting room"}
    assert all(task.user_id == user_id and task.source_email_id == email_id for task in tasks.values())
    assert tasks["Send quarterly report"].priority == "high"
    assert tasks["Send quarterly report"].due_date.date().isoformat() == "2030-01-15"


async def test_parallel_tool_calls_update_every_task(client, session_maker):
    user_id, headers = await login(client)
    async with session_maker() as db:
        tasks = [Task(user_id=user_id, title=f"Task {i}") for i in range(3)]
        db.add_all(tasks)
        await db.commit()
        ids = [str(task.id) for task in tasks]

    async def mark_all_done(messages, info):
        if last_result(messages):
            return ModelResponse(parts=[TextPart(content="All done.")])
        return ModelResponse(
            parts=[ToolCallPart("update_task", {"task_id": task_id, "status": "done"}) for task_id in ids]
        )

    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(mark_all_done))
    try:
        response = await client.post("/api/agent/chat", headers=headers, json={"message": "Mark all tasks done"})
    finally:
        app.dependency_overrides.pop(agent_dependency, None)

    assert response.status_code == 200, response.text
    async with session_maker() as db:
        assert {task.status for task in (await db.execute(select(Task))).scalars()} == {"done"}
