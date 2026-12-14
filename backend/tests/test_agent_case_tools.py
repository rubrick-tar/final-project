import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select, update

from app.core.encryption import encrypt_token
from app.llm.provider import LLMRateLimitError, LLMUnavailableError
from app.models import ActionApproval, CaseEmail, ConnectedAccount, Email, RmaCase, WarrantyRule
from app.services.warranty import add_months
from tests.test_agent_email_tools import run, script
from tests.helpers import OTHER, add_email, login
from tests.test_email_draft import provider

__all__ = ["provider", "script"]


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


async def add_rule(session_maker, user_id, product, months):
    async with session_maker() as db:
        db.add(WarrantyRule(user_id=user_id, product=product, months=months))
        await db.commit()


async def test_check_warranty_for_uses_own_rules(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_rule(session_maker, user_id, "ноутбук", 12)
    await add_rule(session_maker, other_id, "принтер", 24)
    recent = (date.today() - timedelta(days=30)).isoformat()

    active = await run(client, headers, script, "check_warranty_for", product="ноутбук Lenovo", purchase_date=recent)
    expired = await run(client, headers, script, "check_warranty_for", product="ноутбук", purchase_date="2001-01-10")
    foreign = await run(client, headers, script, "check_warranty_for", product="принтер", purchase_date=recent)

    assert active["status"] == "Potentially Eligible" and "12-month" in active["reasons"][0]
    assert active["checked_on"] and "serial number" in active["note"]
    assert expired["status"] == "Expired"
    assert foreign["status"] == "Requires Manual Review"


async def test_check_warranty_for_rejects_bad_or_future_dates(client, session_maker, script):
    user_id, headers = await login(client)
    await add_rule(session_maker, user_id, "ноутбук", 12)
    future = (date.today() + timedelta(days=5)).isoformat()

    bad = await run(client, headers, script, "check_warranty_for", product="ноутбук", purchase_date="10 березня")
    ahead = await run(client, headers, script, "check_warranty_for", product="ноутбук", purchase_date=future)
    dotted = await run(client, headers, script, "check_warranty_for", product="ноутбук", purchase_date="10.01.2001")

    assert bad == "Give the purchase date as YYYY-MM-DD."
    assert ahead["status"] == "Requires Manual Review"
    assert dotted["status"] == "Expired"


async def link_email(session_maker, user_id, case_id, sender, days_ago, own_address="desk@example.com", message_id=None):
    async with session_maker() as db:
        account = await db.scalar(
            select(ConnectedAccount).where(ConnectedAccount.user_id == user_id, ConnectedAccount.email_address == own_address)
        )
        if account is None:
            account = ConnectedAccount(user_id=user_id, email_address=own_address, encrypted_access_token=encrypt_token("a"))
            db.add(account)
            await db.flush()
        email = Email(
            user_id=user_id,
            connected_account_id=account.id,
            provider_message_id=message_id or uuid4().hex,
            sender=sender,
            subject="Case",
            received_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
            case_checked_at=datetime.now(timezone.utc),
        )
        db.add(email)
        await db.flush()
        db.add(CaseEmail(case_id=case_id, email_id=email.id))
        await db.commit()


async def test_attention_lists_customers_waiting_for_a_reply(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    waiting = await add_case(session_maker, user_id, 1, customer_name="Anna")
    answered = await add_case(session_maker, user_id, 2, customer_name="Bohdan")
    fresh = await add_case(session_maker, user_id, 3, customer_name="Olena")
    closed = await add_case(session_maker, user_id, 4, status="Closed")
    foreign = await add_case(session_maker, other_id, 1)
    await link_email(session_maker, user_id, waiting, "Anna <anna@example.com>", 5)
    await link_email(session_maker, user_id, answered, "bohdan@example.com", 6)
    await link_email(session_maker, user_id, answered, "Desk <DESK@example.com>", 4)
    await link_email(session_maker, user_id, fresh, "olena@example.com", 0)
    await link_email(session_maker, user_id, closed, "x@example.com", 9)
    await link_email(session_maker, other_id, foreign, "y@example.com", 9)

    every = await run(client, headers, script, "get_attention_list")
    older = await run(client, headers, script, "get_attention_list", min_days_waiting=2)

    assert [(c["number"], c["days_waiting"]) for c in every["awaiting_reply"]] == [(1, 5), (3, 0)]
    assert [c["number"] for c in older["awaiting_reply"]] == [1]
    assert every["today"] == datetime.now(timezone.utc).date().isoformat()


async def test_attention_lists_stale_review_and_ending_warranty(client, session_maker, script):
    user_id, headers = await login(client)
    await add_rule(session_maker, user_id, "ноутбук", 12)
    today = datetime.now(timezone.utc).date()
    stale = await add_case(session_maker, user_id, 1, status="Waiting for Information")
    await add_case(session_maker, user_id, 2, status="Waiting for Information")
    await add_case(session_maker, user_id, 3, warranty_status="Requires Manual Review")
    await add_case(session_maker, user_id, 4, product_name="ноутбук", purchase_date=add_months(today, -12) + timedelta(days=10))
    await add_case(session_maker, user_id, 5, product_name="ноутбук", purchase_date=add_months(today, -6))
    await add_case(
        session_maker, user_id, 6, status="Closed", product_name="ноутбук", purchase_date=add_months(today, -12) + timedelta(days=3)
    )
    async with session_maker() as db:
        await db.execute(
            update(RmaCase).where(RmaCase.id == stale).values(updated_at=datetime.now(timezone.utc) - timedelta(days=8))
        )
        await db.commit()
    await add_email(session_maker, user_id)

    result = await run(client, headers, script, "get_attention_list")

    assert [(c["number"], c["days_without_answer"]) for c in result["waiting_for_customer_too_long"]] == [(1, 8)]
    assert [c["number"] for c in result["needs_manual_review"]] == [3]
    assert [c["number"] for c in result["warranty_ends_soon"]] == [4]
    assert result["warranty_ends_soon"][0]["warranty_ends"] == (today + timedelta(days=10)).isoformat()
    assert result["unscanned_emails"] == 1


async def test_attention_list_is_empty_for_a_new_user(client, script):
    _, headers = await login(client)

    result = await run(client, headers, script, "get_attention_list")

    assert result["awaiting_reply"] == [] and result["warranty_ends_soon"] == [] and result["unscanned_emails"] == 0


async def test_batch_info_requests_wait_for_one_approval(client, session_maker, script, provider):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    asks = await add_case(session_maker, user_id, 1, customer_name="Anna", missing_info=["serial_number"])
    proof = await add_case(session_maker, user_id, 2, missing_info=["proof_of_purchase"])
    replied = await add_case(session_maker, user_id, 3, missing_info=["serial_number"])
    waiting = await add_case(session_maker, user_id, 4, status="Waiting for Information", missing_info=["serial_number"])
    complete = await add_case(session_maker, user_id, 5, missing_info=[])
    await add_case(session_maker, user_id, 6, missing_info=["serial_number"])
    foreign = await add_case(session_maker, other_id, 1, missing_info=["serial_number"])
    await link_email(session_maker, user_id, asks, "anna@example.com", 2)
    await link_email(session_maker, user_id, proof, "petro@example.com", 2)
    await link_email(session_maker, user_id, replied, "ivan@example.com", 3)
    await link_email(session_maker, user_id, replied, "desk@example.com", 1)
    await link_email(session_maker, user_id, waiting, "olha@example.com", 2)
    await link_email(session_maker, user_id, complete, "maria@example.com", 2)
    await link_email(session_maker, other_id, foreign, "x@example.com", 2)

    result = await run(client, headers, script, "draft_info_requests", missing="serial_number")

    assert result["status"] == "pending_approval" and result["cases"] == [1]
    assert provider.calls == []
    async with session_maker() as db:
        approval = (await db.execute(select(ActionApproval))).scalar_one()
    [draft] = approval.arguments["drafts"]
    assert draft["number"] == 1 and draft["customer"] == "Anna" and draft["missing"] == ["serial number"]
    assert draft["body"] == "Short summary."

    approved = await client.post(f"/api/agent/approvals/{approval.id}/approve", headers=headers)

    assert approved.status_code == 200
    assert approved.json()["result"] == {"saved": [{"number": 1, "draft_id": "d1"}], "failed": []}
    assert [call[2] for call in provider.calls] == ["Short summary."]


async def test_batch_without_filter_takes_any_missing_item(client, session_maker, script):
    user_id, headers = await login(client)
    first = await add_case(session_maker, user_id, 1, missing_info=["serial_number"])
    second = await add_case(session_maker, user_id, 2, missing_info=["proof_of_purchase"])
    await link_email(session_maker, user_id, first, "a@example.com", 1)
    await link_email(session_maker, user_id, second, "b@example.com", 1)

    every = await run(client, headers, script, "draft_info_requests")
    one = await run(client, headers, script, "draft_info_requests", limit=1)

    assert every["cases"] == [1, 2] and one["cases"] == [1]


async def test_batch_with_nothing_to_ask_or_bad_item(client, session_maker, script):
    _, headers = await login(client)

    empty = await run(client, headers, script, "draft_info_requests")
    unknown = await run(client, headers, script, "draft_info_requests", missing="colour")

    assert empty.startswith("No open case")
    assert unknown.startswith("Unknown item.")
    async with session_maker() as db:
        assert (await db.execute(select(ActionApproval))).scalars().all() == []


async def test_batch_stops_when_the_ai_service_is_busy(client, session_maker, script):
    user_id, headers = await login(client)
    case_id = await add_case(session_maker, user_id, 1, missing_info=["serial_number"])
    await link_email(session_maker, user_id, case_id, "a@example.com", 1)
    script.llm.error = LLMRateLimitError("busy")

    result = await run(client, headers, script, "draft_info_requests")

    assert result == "The AI service is busy. Try again in a minute."


async def test_batch_approval_skips_foreign_or_broken_drafts(client, session_maker, provider):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    own = await add_email(session_maker, user_id, "own")
    foreign = await add_email(session_maker, other_id, "foreign")
    drafts = [
        {"number": 1, "email_id": str(own), "body": "Please send the serial number."},
        {"number": 2, "email_id": str(foreign), "body": "Leak"},
        {"number": 3, "email_id": "nope", "body": "Bad id"},
        {"number": 4, "email_id": str(own), "body": "   "},
    ]
    async with session_maker() as db:
        good = ActionApproval(user_id=user_id, tool_name="save_email_drafts", arguments={"drafts": drafts})
        broken = ActionApproval(user_id=user_id, tool_name="save_email_drafts", arguments={"drafts": "all"})
        db.add_all([good, broken])
        await db.commit()

    result = await client.post(f"/api/agent/approvals/{good.id}/approve", headers=headers)
    invalid = await client.post(f"/api/agent/approvals/{broken.id}/approve", headers=headers)

    assert result.json()["result"] == {"saved": [{"number": 1, "draft_id": "d1"}], "failed": [2, 3, 4]}
    assert [call[2] for call in provider.calls] == ["Please send the serial number."]
    assert invalid.status_code == 422


CASE_JSON = json.dumps({"case_type": "Warranty Claim", "product_name": "printer"})


async def test_scan_creates_cases_from_unchecked_emails_only_once(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_email(session_maker, user_id, "m1")
    foreign = await add_email(session_maker, other_id, "m2")
    script.llm.reply = CASE_JSON

    first = await run(client, headers, script, "scan_new_emails")
    again = await run(client, headers, script, "scan_new_emails")

    assert (first["scanned"], first["cases_created"], first["remaining"]) == (1, 1, 0)
    assert again["scanned"] == 0 and script.llm.calls == 1
    async with session_maker() as db:
        assert (await db.get(Email, foreign)).case_checked_at is None


async def test_scan_respects_the_limit_and_reports_what_remains(client, session_maker, script):
    user_id, headers = await login(client)
    await add_email(session_maker, user_id, "m1", received_day=1)
    await add_email(session_maker, user_id, "m2", received_day=2)
    script.llm.reply = CASE_JSON

    result = await run(client, headers, script, "scan_new_emails", limit=0)

    assert (result["scanned"], result["remaining"]) == (1, 1)


async def test_scan_reports_a_busy_or_unavailable_ai_service(client, session_maker, script):
    user_id, headers = await login(client)
    await add_email(session_maker, user_id, "m1")
    script.llm.error = LLMRateLimitError("busy")
    assert (await run(client, headers, script, "scan_new_emails"))["stopped_by_limit"] is True

    script.llm.error = LLMUnavailableError("down")
    assert await run(client, headers, script, "scan_new_emails") == "The AI service is not available now. Try again later."


async def set_age(session_maker, case_id, days):
    async with session_maker() as db:
        await db.execute(update(RmaCase).where(RmaCase.id == case_id).values(updated_at=datetime.now(timezone.utc) - timedelta(days=days)))
        await db.commit()


async def test_close_stale_waits_for_one_approval_then_closes_only_still_waiting_cases(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    old = await add_case(session_maker, user_id, 1, status="Waiting for Information", customer_name="Anna")
    recent = await add_case(session_maker, user_id, 2, status="Waiting for Information")
    not_waiting = await add_case(session_maker, user_id, 3, status="New")
    foreign = await add_case(session_maker, other_id, 4, status="Waiting for Information")
    for case_id, days in ((old, 20), (recent, 3), (not_waiting, 30), (foreign, 30)):
        await set_age(session_maker, case_id, days)

    result = await run(client, headers, script, "close_stale_cases")

    assert result["status"] == "pending_approval" and result["cases"] == [1] and result["stopped_by_limit"] is False
    async with session_maker() as db:
        assert (await db.get(RmaCase, old)).status == "Waiting for Information"
        approval = (await db.execute(select(ActionApproval))).scalar_one()
        assert approval.arguments["cases"][0]["days_waiting"] == 20
        (await db.get(RmaCase, old)).status = "Under Review"
        await db.commit()

    approved = await client.post(f"/api/agent/approvals/{approval.id}/approve", headers=headers)

    assert approved.json()["result"] == {"closed": [], "skipped": [1]}
    async with session_maker() as db:
        assert (await db.get(RmaCase, old)).status == "Under Review"


async def test_close_stale_approval_closes_the_waiting_cases(client, session_maker, script):
    user_id, headers = await login(client)
    first = await add_case(session_maker, user_id, 1, status="Waiting for Information")
    second = await add_case(session_maker, user_id, 2, status="Waiting for Information")
    await set_age(session_maker, first, 15)
    await set_age(session_maker, second, 30)

    result = await run(client, headers, script, "close_stale_cases", days=14)
    approved = await client.post(f"/api/agent/approvals/{result['approval_id']}/approve", headers=headers)

    assert result["cases"] == [2, 1]
    assert approved.json()["result"] == {"closed": [2, 1], "skipped": []}
    async with session_maker() as db:
        assert {(await db.get(RmaCase, case_id)).status for case_id in (first, second)} == {"Closed"}


async def test_close_stale_with_nothing_to_close_creates_no_approval(client, session_maker, script):
    user_id, headers = await login(client)
    recent = await add_case(session_maker, user_id, 1, status="Waiting for Information")
    await set_age(session_maker, recent, 2)

    result = await run(client, headers, script, "close_stale_cases", days=14)

    assert result == "No case has been waiting for the customer's answer for 14 days or more."
    async with session_maker() as db:
        assert (await db.execute(select(ActionApproval))).first() is None


async def test_close_approval_ignores_foreign_or_broken_items(client, session_maker):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    foreign = await add_case(session_maker, other_id, 1, status="Waiting for Information")
    own = await add_case(session_maker, user_id, 2, status="Waiting for Information")
    items = [{"case_id": str(foreign), "number": 1}, {"case_id": "nope", "number": 5}, {"case_id": str(own), "number": 2}]
    async with session_maker() as db:
        good = ActionApproval(user_id=user_id, tool_name="close_cases", arguments={"cases": items})
        broken = ActionApproval(user_id=user_id, tool_name="close_cases", arguments={"cases": "all"})
        db.add_all([good, broken])
        await db.commit()

    result = await client.post(f"/api/agent/approvals/{good.id}/approve", headers=headers)
    invalid = await client.post(f"/api/agent/approvals/{broken.id}/approve", headers=headers)

    assert result.json()["result"] == {"closed": [2], "skipped": [1, 5]}
    assert invalid.status_code == 422
    async with session_maker() as db:
        assert (await db.get(RmaCase, foreign)).status == "Waiting for Information"


async def test_status_change_accepts_case_number_and_stays_isolated(client, session_maker, script):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    await add_case(session_maker, user_id, 1, customer_name="Anna", status="New")
    await add_case(session_maker, other_id, 1, customer_name="Foreign", status="New")

    result = await run(client, headers, script, "update_case_status", case_id="1", status="Under Review")
    assert result["status"] == "pending_approval"

    async with session_maker() as db:
        approval = await db.scalar(select(ActionApproval).where(ActionApproval.user_id == user_id))
        assert approval.arguments["number"] == 1 and approval.arguments["status"] == "Under Review"

    missing = await run(client, headers, script, "update_case_status", case_id="9", status="Closed")
    assert "not found" in missing.lower()
