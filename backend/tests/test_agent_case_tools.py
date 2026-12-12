from sqlalchemy import select

from app.models import ActionApproval, CaseEmail, RmaCase
from tests.test_agent_email_tools import run, script
from tests.test_classification_routes import OTHER, add_email, login

__all__ = ["script"]


async def add_case(session_maker, user_id, number=1, **fields):
    async with session_maker() as db:
        case = RmaCase(user_id=user_id, number=number, **fields)
        db.add(case)
        await db.commit()
        return case.id


async def test_search_cases_filters_and_isolation(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_case(session_maker, user_id, 1, customer_name="Anna", product_name="Printer")
    await add_case(session_maker, user_id, 2, customer_name="Bohdan", product_name="Laptop", status="Closed")
    await add_case(session_maker, other_id, 3, customer_name="Anna Foreign")

    assert {c["number"] for c in await run(client, headers, script, "search_cases")} == {1, 2}
    assert [c["number"] for c in await run(client, headers, script, "search_cases", query="anna")] == [1]
    assert [c["number"] for c in await run(client, headers, script, "search_cases", query="#2")] == [2]
    assert [c["number"] for c in await run(client, headers, script, "search_cases", status="Closed")] == [2]


async def test_get_case_returns_details_and_history(client, session_maker, script):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    case_id = await add_case(
        session_maker, user_id, 5, customer_name="Anna", warranty_status="Expired", warranty_reasons=["Expired on 2025-01-01"], missing_info=["serial_number"]
    )
    async with session_maker() as db:
        db.add(CaseEmail(case_id=case_id, email_id=email_id))
        await db.commit()

    case = await run(client, headers, script, "get_case", case_id=str(case_id))

    assert case["number"] == 5 and case["warranty_status"] == "Expired"
    assert case["missing_info"] == ["serial_number"] and case["warranty_reasons"] == ["Expired on 2025-01-01"]
    assert [e["email_id"] for e in case["emails"]] == [str(email_id)]


async def test_get_case_of_another_user_or_bad_id(client, session_maker, script):
    other_id, _ = await login(client, OTHER)
    foreign = await add_case(session_maker, other_id, 1)
    _, headers = await login(client)

    assert await run(client, headers, script, "get_case", case_id=str(foreign)) == "Case not found."
    assert await run(client, headers, script, "get_case", case_id="nope") == "Case not found."


async def test_status_change_waits_for_approval_then_applies(client, session_maker, script):
    user_id, headers = await login(client)
    case_id = await add_case(session_maker, user_id, 1)

    result = await run(client, headers, script, "update_case_status", case_id=str(case_id), status="Approved")
    async with session_maker() as db:
        assert result["status"] == "pending_approval"
        assert (await db.get(RmaCase, case_id)).status == "New"
        approval = (await db.execute(select(ActionApproval))).scalar_one()

    approved = await client.post(f"/api/agent/approvals/{approval.id}/approve", headers=headers)

    assert approved.status_code == 200 and approved.json()["result"]["status"] == "Approved"
    async with session_maker() as db:
        assert (await db.get(RmaCase, case_id)).status == "Approved"


async def test_rejected_status_change_keeps_case(client, session_maker, script):
    user_id, headers = await login(client)
    case_id = await add_case(session_maker, user_id, 1)
    result = await run(client, headers, script, "update_case_status", case_id=str(case_id), status="Closed")

    await client.post(f"/api/agent/approvals/{result['approval_id']}/reject", headers=headers)

    async with session_maker() as db:
        assert (await db.get(RmaCase, case_id)).status == "New"


async def test_status_change_rejects_unknown_status_and_foreign_case(client, session_maker, script):
    other_id, _ = await login(client, OTHER)
    foreign = await add_case(session_maker, other_id, 1)
    user_id, headers = await login(client)
    mine = await add_case(session_maker, user_id, 1)

    assert (await run(client, headers, script, "update_case_status", case_id=str(mine), status="Whatever")).startswith("Unknown status")
    assert await run(client, headers, script, "update_case_status", case_id=str(foreign), status="Closed") == "Case not found."
    async with session_maker() as db:
        assert (await db.execute(select(ActionApproval))).first() is None
