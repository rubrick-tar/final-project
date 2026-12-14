from datetime import date, timedelta

from sqlalchemy import select

from app.models import ActionApproval, WarrantyRule
from app.services.warranty import add_months
from tests.helpers import OTHER, login
from tests.test_agent_email_tools import run, script
from tests.test_email_draft import provider

__all__ = ["provider", "script"]

HEADER = "serial_number,product,model,sold_on,channel,order_number,customer_email\n"


def sold(months_ago, days_shift=0):
    today = date.today()
    return add_months(today, -months_ago) + timedelta(days=days_shift)


async def load(client, headers, rows, rules=()):
    for product, months in rules:
        await client.post("/api/warranty-rules", json={"product": product, "months": months}, headers=headers)
    lines = "".join(f"{serial},{product},{model},{when.isoformat()},,,\n" for serial, product, model, when in rows)
    result = await client.post("/api/sales-records/import", json={"content": HEADER + lines}, headers=headers)
    assert result.status_code == 200 and not result.json()["errors"]


async def test_gaps_list_products_without_rules_and_isolate_users(client, script):
    _, headers = await login(client)
    _, other = await login(client, OTHER)
    await load(client, headers, [
        ("1", "Laser Printer", "LP-1", sold(3)), ("2", "Laser Printer", "LP-2", sold(3)),
        ("3", "Toaster", "T-1", sold(1)), ("4", "Kettle", "K-1", sold(1)), ("5", "Printer", "P-1", sold(1)),
    ], [("Printer", 24)])
    await load(client, other, [("9", "Foreign Fridge", "F-1", sold(1))])

    result = await run(client, headers, script, "find_rule_gaps")

    assert result["units_in_registry"] == 5 and result["units_with_rule"] == 3 and result["units_without_rule"] == 2
    assert [item["product"] for item in result["products_without_rule"]] == ["Kettle", "Toaster"]
    assert result["products_without_rule"][0]["models"] == ["K-1"]


async def test_gaps_report_conflicting_rules(client, script):
    _, headers = await login(client)
    await load(client, headers, [("1", "Laser Printer", "", sold(1))], [("Laser", 12), ("Print", 24)])

    result = await run(client, headers, script, "find_rule_gaps")

    assert result["products_without_rule"][0]["reason"] == "Several rules match with different terms"


async def test_tools_tell_when_the_registry_is_empty(client, script):
    _, headers = await login(client)

    for name in ("find_rule_gaps", "forecast_warranty_expiry"):
        assert (await run(client, headers, script, name)).startswith("The sales registry is empty")


async def test_forecast_counts_units_ending_in_the_period_by_model(client, script):
    _, headers = await login(client)
    await load(client, headers, [
        ("1", "Printer", "A", sold(12, 5)), ("2", "Printer", "A", sold(12, 20)), ("3", "Printer", "B", sold(12, 10)),
        ("4", "Printer", "A", sold(12, 60)), ("5", "Printer", "A", sold(30)), ("6", "Toaster", "T", sold(12, 5)),
    ], [("Printer", 12)])

    result = await run(client, headers, script, "forecast_warranty_expiry", days=30)

    assert result["units_ending"] == 3
    assert [(g["model"], g["units"]) for g in result["by_product_and_model"]] == [("A", 2), ("B", 1)]
    assert result["units_not_forecast_without_a_single_rule"] == 1
    wider = await run(client, headers, script, "forecast_warranty_expiry", days=90)
    assert wider["units_ending"] == 4


async def test_proposed_rules_wait_for_approval_then_are_added_once(client, session_maker, script):
    _, headers = await login(client)
    await client.post("/api/warranty-rules", json={"product": "Laptop", "months": 12}, headers=headers)
    rules = [
        {"product": " Toaster ", "months": 24}, {"product": "laptop", "months": 36},
        {"product": "Kettle", "months": 0}, {"product": "Kettle", "months": 12}, {"product": "Kettle", "months": 12},
    ]

    result = await run(client, headers, script, "propose_warranty_rules", rules=rules)

    assert result["status"] == "pending_approval" and result["products"] == ["Toaster", "Kettle"]
    assert result["skipped"] == ["laptop", "Kettle", "Kettle"]
    async with session_maker() as db:
        assert len((await db.execute(select(WarrantyRule))).scalars().all()) == 1
        approval = (await db.execute(select(ActionApproval))).scalar_one()

    approved = await client.post(f"/api/agent/approvals/{approval.id}/approve", headers=headers)

    assert approved.json()["result"] == {"added": ["Toaster", "Kettle"], "skipped": []}
    async with session_maker() as db:
        assert {r.product: r.months for r in (await db.execute(select(WarrantyRule))).scalars()} == {
            "Laptop": 12, "Toaster": 24, "Kettle": 12,
        }


async def test_proposing_only_existing_rules_creates_no_approval(client, session_maker, script):
    _, headers = await login(client)
    await client.post("/api/warranty-rules", json={"product": "Laptop", "months": 12}, headers=headers)

    result = await run(client, headers, script, "propose_warranty_rules", rules=[{"product": "LAPTOP", "months": 24}])

    assert result == {"status": "nothing_to_add", "skipped": ["LAPTOP"]}
    async with session_maker() as db:
        assert (await db.execute(select(ActionApproval))).first() is None


async def test_rule_approval_skips_rules_added_meanwhile_and_rejects_bad_arguments(client, session_maker):
    user_id, headers = await login(client)
    async with session_maker() as db:
        good = ActionApproval(user_id=user_id, tool_name="add_warranty_rules", arguments={"rules": [
            {"product": "Laptop", "months": 12}, {"product": "Phone", "months": 500}, {"product": "Tablet", "months": 12},
        ]})
        broken = ActionApproval(user_id=user_id, tool_name="add_warranty_rules", arguments={"rules": "all"})
        db.add_all([good, broken])
        await db.commit()
    await client.post("/api/warranty-rules", json={"product": "laptop", "months": 6}, headers=headers)

    result = await client.post(f"/api/agent/approvals/{good.id}/approve", headers=headers)
    invalid = await client.post(f"/api/agent/approvals/{broken.id}/approve", headers=headers)

    assert result.json()["result"] == {"added": ["Tablet"], "skipped": ["Laptop", "Phone"]}
    assert invalid.status_code == 422
