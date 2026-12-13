import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from app.agent.agent import build_agent
from app.api.routes.agent import agent_dependency
from app.llm.client import get_llm_provider
from app.main import app
from app.models import CaseEmail, RmaCase
from tests.helpers import OTHER, FakeLLM, add_email, login


def last_result(messages):
    returns = [part for part in messages[-1].parts if isinstance(part, ToolReturnPart)]
    return returns[0] if returns else None


async def plan_status_change(messages, info):
    result = last_result(messages)
    if result is None:
        return ModelResponse(parts=[ToolCallPart("search_cases", {"query": "Anna"})])
    if result.tool_name == "search_cases":
        return ModelResponse(parts=[ToolCallPart("get_case", {"case_id": result.content[0]["id"]})])
    if result.tool_name == "get_case":
        return ModelResponse(
            parts=[ToolCallPart("update_case_status", {"case_id": result.content["id"], "status": "Under Review"})]
        )
    return ModelResponse(parts=[TextPart(content="I propose moving the case to review. Please approve.")])


@pytest.fixture
def scenario():
    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(plan_status_change))
    yield
    app.dependency_overrides.pop(agent_dependency, None)


async def add_case(session_maker, user_id, number, **fields):
    async with session_maker() as db:
        case = RmaCase(user_id=user_id, number=number, **fields)
        db.add(case)
        await db.commit()
        return case.id


async def test_find_a_case_and_change_its_status_after_approval(client, session_maker, scenario):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_case(session_maker, other_id, 1, customer_name="Anna Foreign")
    case_id = await add_case(session_maker, user_id, 1, customer_name="Anna")

    response = await client.post("/api/agent/chat", headers=headers, json={"message": "Review the case from Anna"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reply"] == "I propose moving the case to review. Please approve."
    [approval] = body["approvals"]
    assert approval["tool_name"] == "update_case_status" and approval["status"] == "pending"
    async with session_maker() as db:
        assert (await db.get(RmaCase, case_id)).status == "New"

    messages = (await client.get(f"/api/agent/conversations/{body['conversation_id']}/messages", headers=headers)).json()
    assert [m["tool_name"] for m in messages if m["role"] == "tool_call"] == [
        "search_cases",
        "get_case",
        "update_case_status",
    ]

    approved = await client.post(f"/api/agent/approvals/{approval['id']}/approve", headers=headers)
    assert approved.status_code == 200
    async with session_maker() as db:
        assert (await db.get(RmaCase, case_id)).status == "Under Review"


async def test_parallel_tool_calls_all_return(client, session_maker):
    user_id, headers = await login(client)
    ids = [str(await add_case(session_maker, user_id, number, customer_name=f"C{number}")) for number in (1, 2, 3)]
    seen = []

    async def read_all(messages, info):
        if last_result(messages):
            seen.append(len([p for p in messages[-1].parts if isinstance(p, ToolReturnPart)]))
            return ModelResponse(parts=[TextPart(content="Read all.")])
        return ModelResponse(parts=[ToolCallPart("get_case", {"case_id": case_id}) for case_id in ids])

    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(read_all))
    try:
        response = await client.post("/api/agent/chat", headers=headers, json={"message": "Read all my cases"})
    finally:
        app.dependency_overrides.pop(agent_dependency, None)

    assert response.status_code == 200, response.text
    assert seen == [3]


async def tool_names(client, headers, body):
    url = f"/api/agent/conversations/{body['conversation_id']}/messages"
    return [m["tool_name"] for m in (await client.get(url, headers=headers)).json() if m["role"] == "tool_call"]


async def test_morning_routine_chains_scan_attention_and_batch_requests(client, session_maker):
    user_id, headers = await login(client)
    await add_email(session_maker, user_id, "m1")
    next_tool = {None: "scan_new_emails", "scan_new_emails": "get_attention_list", "get_attention_list": "draft_info_requests"}

    async def routine(messages, info):
        result = last_result(messages)
        name = next_tool.get(result.tool_name if result else None)
        if name is None:
            return ModelResponse(parts=[TextPart(content="Scanned, reviewed and prepared the requests.")])
        return ModelResponse(parts=[ToolCallPart(name, {})])

    llm = FakeLLM(reply='{"case_type": "Warranty Claim", "product_name": "printer"}')
    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(routine))
    app.dependency_overrides[get_llm_provider] = lambda: llm
    try:
        response = await client.post("/api/agent/chat", headers=headers, json={"message": "Start my day"})
    finally:
        app.dependency_overrides.pop(agent_dependency, None)
        app.dependency_overrides.pop(get_llm_provider, None)

    assert response.status_code == 200, response.text
    body = response.json()
    assert await tool_names(client, headers, body) == ["scan_new_emails", "get_attention_list", "draft_info_requests"]
    [approval] = body["approvals"]
    assert approval["tool_name"] == "save_email_drafts" and approval["status"] == "pending"
    assert [draft["number"] for draft in approval["arguments"]["drafts"]] == [1]


@pytest.mark.parametrize(
    ("fields", "expected_tools", "expected_approval"),
    [
        ({"warranty_status": "Expired"}, ["search_cases", "get_case", "generate_reply"], None),
        (
            {"warranty_status": "Insufficient Information", "missing_info": ["serial_number"]},
            ["search_cases", "get_case", "generate_reply", "save_email_draft"],
            "save_email_draft",
        ),
    ],
)
async def test_handling_a_case_branches_on_the_warranty_result(client, session_maker, fields, expected_tools, expected_approval):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id, "m1")
    case_id = await add_case(session_maker, user_id, 1, customer_name="Anna", **fields)
    async with session_maker() as db:
        db.add(CaseEmail(case_id=case_id, email_id=email_id))
        await db.commit()

    async def handle(messages, info):
        result = last_result(messages)
        if result is None:
            return ModelResponse(parts=[ToolCallPart("search_cases", {"query": "Anna"})])
        if result.tool_name == "search_cases":
            return ModelResponse(parts=[ToolCallPart("get_case", {"case_id": result.content[0]["id"]})])
        if result.tool_name == "get_case":
            return ModelResponse(parts=[ToolCallPart("generate_reply", {"email_id": result.content["emails"][0]["email_id"]})])
        if result.tool_name == "generate_reply" and fields["warranty_status"] != "Expired":
            return ModelResponse(parts=[ToolCallPart("save_email_draft", {"email_id": str(email_id), "body": result.content})])
        return ModelResponse(parts=[TextPart(content="Handled.")])

    app.dependency_overrides[agent_dependency] = lambda: build_agent(FunctionModel(handle))
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(reply="Dear Anna, here is the next step.")
    try:
        response = await client.post("/api/agent/chat", headers=headers, json={"message": "Handle the case from Anna"})
    finally:
        app.dependency_overrides.pop(agent_dependency, None)
        app.dependency_overrides.pop(get_llm_provider, None)

    assert response.status_code == 200, response.text
    body = response.json()
    assert await tool_names(client, headers, body) == expected_tools
    assert [approval["tool_name"] for approval in body["approvals"]] == ([expected_approval] if expected_approval else [])
