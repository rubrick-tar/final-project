import json
from datetime import datetime, timezone

import pytest

from app.llm.client import get_llm_provider
from app.llm.provider import LLMRateLimitError
from app.main import app
from app.models import CaseEmail, Email, RmaCase
from tests.test_cases_service import OTHER_USER, ScriptedLLM, add_message, data
from tests.test_emails import USER, add_account, register_and_login


async def add_case(session_maker, user_id, number=1, **fields):
    async with session_maker() as session:
        case = RmaCase(user_id=user_id, number=number, **fields)
        session.add(case)
        await session.commit()
        return case.id


@pytest.fixture
def llm():
    fake = ScriptedLLM()
    app.dependency_overrides[get_llm_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm_provider, None)


async def test_cases_require_authentication(client):
    for method, url in [("get", "/api/cases"), ("get", "/api/cases/stats"), ("post", "/api/cases/scan")]:
        assert (await getattr(client, method)(url)).status_code == 401


async def test_list_filters_search_and_pagination(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await add_case(session_maker, user_id, 1, customer_name="Anna", product_name="Printer", case_type="Warranty Claim")
    await add_case(session_maker, user_id, 2, customer_name="Bohdan", product_name="Laptop", product_model="X1", case_type="Return Request", status="Approved")
    await add_case(session_maker, user_id, 3, customer_name="100% Fan", product_name="Phone")

    everything = (await client.get("/api/cases", headers=headers)).json()
    by_number = (await client.get("/api/cases?q=%232", headers=headers)).json()
    by_name = (await client.get("/api/cases?q=anna", headers=headers)).json()
    by_model = (await client.get("/api/cases?q=x1", headers=headers)).json()
    by_type = (await client.get("/api/cases?case_type=Return Request", headers=headers)).json()
    by_status = (await client.get("/api/cases?status=Approved", headers=headers)).json()
    wildcard = (await client.get("/api/cases?q=%25", headers=headers)).json()
    paged = (await client.get("/api/cases?limit=1&offset=1", headers=headers)).json()

    assert everything["total"] == 3
    assert [c["number"] for c in by_number["items"]] == [2]
    assert [c["number"] for c in by_name["items"]] == [1]
    assert [c["number"] for c in by_model["items"]] == [2]
    assert [c["number"] for c in by_type["items"]] == [2]
    assert [c["number"] for c in by_status["items"]] == [2]
    assert [c["number"] for c in wildcard["items"]] == [3]
    assert paged["total"] == 3 and len(paged["items"]) == 1


async def test_cases_are_isolated_between_users(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    _, other = await register_and_login(client, OTHER_USER)
    case_id = await add_case(session_maker, user_id, 1, customer_name="Anna")

    assert (await client.get("/api/cases", headers=other)).json() == {"items": [], "total": 0}
    assert (await client.get(f"/api/cases/{case_id}", headers=other)).status_code == 404
    assert (await client.patch(f"/api/cases/{case_id}/status", json={"status": "Closed"}, headers=other)).status_code == 404
    assert (await client.get("/api/cases/stats", headers=other)).json()["total"] == 0


async def test_detail_contains_history_reasons_and_missing_info(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await add_message(session_maker, account, "m1", minutes=5)
    await add_message(session_maker, account, "m2", minutes=1)
    case_id = await add_case(
        session_maker, user_id, 1, warranty_status="Insufficient Information", warranty_reasons=["No serial"], missing_info=["serial_number"]
    )
    async with session_maker() as session:
        from sqlalchemy import select

        for email in (await session.execute(select(Email))).scalars():
            session.add(CaseEmail(case_id=case_id, email_id=email.id))
        await session.commit()

    detail = (await client.get(f"/api/cases/{case_id}", headers=headers)).json()

    assert detail["warranty_reasons"] == ["No serial"] and detail["missing_info"] == ["serial_number"]
    assert len(detail["emails"]) == 2
    assert detail["emails"][0]["received_at"] < detail["emails"][1]["received_at"]


async def test_detail_of_case_without_analysis_has_empty_lists(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1)

    detail = (await client.get(f"/api/cases/{case_id}", headers=headers)).json()

    assert detail["warranty_reasons"] == [] and detail["missing_info"] == [] and detail["emails"] == []


async def test_update_status_and_reject_unknown(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1)

    ok = await client.patch(f"/api/cases/{case_id}/status", json={"status": "In Repair"}, headers=headers)
    bad = await client.patch(f"/api/cases/{case_id}/status", json={"status": "Whatever"}, headers=headers)

    assert ok.status_code == 200 and ok.json()["status"] == "In Repair"
    assert bad.status_code == 422
    assert (await client.get(f"/api/cases/{case_id}", headers=headers)).json()["status"] == "In Repair"


async def test_stats_count_statuses_types_and_warranty(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await add_case(session_maker, user_id, 1, warranty_status="Expired")
    await add_case(session_maker, user_id, 2, status="Under Review", case_type="Return Request", warranty_status="Expired")
    await add_case(session_maker, user_id, 3, status="Closed")

    stats = (await client.get("/api/cases/stats", headers=headers)).json()

    assert stats["total"] == 3 and stats["needs_attention"] == 2
    assert stats["by_status"]["New"] == 1 and stats["by_status"]["Approved"] == 0 and len(stats["by_status"]) == 8
    assert stats["by_type"] == {"Other": 2, "Return Request": 1}
    assert stats["by_warranty"] == {"Expired": 2}


async def test_scan_creates_cases(client, session_maker, llm):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await add_message(session_maker, account, "m1")
    llm.replies = [data()]

    result = await client.post("/api/cases/scan", headers=headers)

    assert result.status_code == 200
    assert result.json() == {"scanned": 1, "cases_created": 1, "failed": 0, "remaining": 0, "stopped_by_limit": False}
    assert (await client.get("/api/cases", headers=headers)).json()["total"] == 1


async def test_scan_reports_rate_limit_as_stopped(client, session_maker, llm):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await add_message(session_maker, account, "m1")
    llm.replies = [LLMRateLimitError("slow down")]

    result = (await client.post("/api/cases/scan", headers=headers)).json()

    assert result["stopped_by_limit"] is True and result["remaining"] == 1


async def test_scan_validates_limit(client):
    _, headers = await register_and_login(client, USER)

    assert (await client.post("/api/cases/scan?limit=21", headers=headers)).status_code == 422


EDIT = {"product_name": "laser printer", "product_model": "HL-1110", "serial_number": "E73512K4N901", "purchase_date": "2099-01-01"}


async def test_edit_changes_fields_and_recalculates_the_warranty(client, session_maker):
    from datetime import date

    from app.models import WarrantyRule

    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1, product_name="printer", warranty_status="Insufficient Information")
    async with session_maker() as session:
        session.add(WarrantyRule(user_id=user_id, product="printer", months=120))
        await session.commit()
    body = {**EDIT, "purchase_date": date.today().isoformat(), "proof_of_purchase": True, "issue_description": "Red light"}

    response = await client.patch(f"/api/cases/{case_id}", json=body, headers=headers)
    detail = (await client.get(f"/api/cases/{case_id}", headers=headers)).json()

    assert response.status_code == 200
    assert response.json()["serial_number"] == "E73512K4N901" and response.json()["warranty_status"] == "Potentially Eligible"
    assert detail["missing_info"] == [] and detail["proof_of_purchase"] is True


async def test_edit_changes_only_the_fields_that_were_sent(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1, customer_name="Anna", serial_number="OLD", proof_of_purchase=True)

    response = await client.patch(f"/api/cases/{case_id}", json={"serial_number": "  NEW1  "}, headers=headers)

    assert response.json()["serial_number"] == "NEW1"
    assert response.json()["customer_name"] == "Anna" and response.json()["proof_of_purchase"] is True


async def test_edit_can_clear_a_field_with_blank_or_null(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1, serial_number="S1", product_model="M1", proof_of_purchase=True)

    response = await client.patch(f"/api/cases/{case_id}", json={"serial_number": "   ", "product_model": None, "proof_of_purchase": None}, headers=headers)

    assert response.json()["serial_number"] is None and response.json()["product_model"] is None
    assert response.json()["proof_of_purchase"] is True


@pytest.mark.parametrize(
    "body",
    [{"customer_email": "not-an-email"}, {"purchase_date": "13.12.2026"}, {"serial_number": "x" * 129}, {"status": "Closed"}, {"number": 5}],
)
async def test_edit_rejects_invalid_or_unknown_fields(client, session_maker, body):
    user_id, headers = await register_and_login(client, USER)
    case_id = await add_case(session_maker, user_id, 1)

    assert (await client.patch(f"/api/cases/{case_id}", json=body, headers=headers)).status_code == 422


async def test_edit_is_private_and_needs_authentication(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    _, other = await register_and_login(client, OTHER_USER)
    case_id = await add_case(session_maker, user_id, 1, serial_number="MINE")

    assert (await client.patch(f"/api/cases/{case_id}", json={"serial_number": "X"})).status_code == 401
    assert (await client.patch(f"/api/cases/{case_id}", json={"serial_number": "X"}, headers=other)).status_code == 404
