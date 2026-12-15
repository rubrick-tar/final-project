from datetime import date, timedelta

from tests.test_cases_api import add_case
from tests.test_emails import OTHER, USER, register_and_login

HEADER = "serial_number,product,model,sold_on,channel,order_number,customer_email\n"


def days_ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


async def setup(client, headers, rows):
    await client.post("/api/warranty-rules", json={"product": "Printer", "months": 24}, headers=headers)
    if rows:
        await client.post("/api/sales-records/import", json={"content": HEADER + rows}, headers=headers)


async def recheck(client, headers, case_id):
    edited = await client.patch(f"/api/cases/{case_id}", json={"issue_description": "Does not print"}, headers=headers)
    assert edited.status_code == 200
    return (await client.get(f"/api/cases/{case_id}", headers=headers)).json()


async def test_registry_fills_missing_purchase_data_and_counts_as_proof(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-100,Laser Printer,HL-1110,{days_ago(30)},web shop,A-1,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="sn 100")

    case = await recheck(client, headers, case_id)

    assert case["warranty_status"] == "Potentially Eligible"
    assert case["purchase_date"] == days_ago(30)
    assert case["proof_of_purchase"] is True
    assert (case["product_name"], case["product_model"]) == ("Laser Printer", "HL-1110")
    assert "proof_of_purchase" not in case["missing_info"] and "purchase_date" not in case["missing_info"]
    assert any(reason.startswith("Verified in the sales registry") and "via web shop" in reason for reason in case["warranty_reasons"])


async def test_matching_date_is_verified(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,,{days_ago(10)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-1", product_name="Printer", purchase_date=date.today() - timedelta(days=10))

    case = await recheck(client, headers, case_id)

    assert case["warranty_status"] == "Potentially Eligible"
    assert case["warranty_reasons"][-1].startswith("Verified in the sales registry")


async def test_date_that_disagrees_with_the_registry_needs_review(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,,{days_ago(400)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-1", product_name="Printer", purchase_date=date.today() - timedelta(days=5))

    case = await recheck(client, headers, case_id)

    assert case["warranty_status"] == "Requires Manual Review"
    assert case["warranty_reasons"] == [
        f"The sales registry says it was sold on {days_ago(400)}, but the case says {days_ago(5)}. Check which date is right."
    ]
    assert case["purchase_date"] == days_ago(5)
    assert case["proof_of_purchase"] is False


async def test_model_that_disagrees_with_the_registry_needs_review(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,HL-1110,{days_ago(10)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-1", product_name="Printer", product_model="MFC-9999")

    case = await recheck(client, headers, case_id)

    assert case["warranty_status"] == "Requires Manual Review"
    assert case["warranty_reasons"] == ["The serial number is registered as Printer HL-1110, but the case names MFC-9999."]


async def test_model_written_differently_is_not_a_conflict(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,HL-1110,{days_ago(10)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-1", product_name="Printer", product_model="Brother hl 1110")

    assert (await recheck(client, headers, case_id))["warranty_status"] == "Potentially Eligible"


async def test_unknown_serial_is_noted_only_when_a_registry_exists(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,,{days_ago(10)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-404", product_name="Printer", purchase_date=date.today() - timedelta(days=10))

    case = await recheck(client, headers, case_id)

    assert case["warranty_reasons"][-1] == "The serial number is not in the sales registry."
    assert case["warranty_status"] == "Insufficient Information"

    other_id, other = await register_and_login(client, OTHER)
    await setup(client, other, "")
    other_case = await add_case(session_maker, other_id, 1, serial_number="SN-404", product_name="Printer", purchase_date=date.today() - timedelta(days=10))
    assert all("registry" not in reason for reason in (await recheck(client, other, other_case))["warranty_reasons"])


async def test_another_users_registry_is_never_used(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    _, other = await register_and_login(client, OTHER)
    await setup(client, other, f"SN-1,Printer,,{days_ago(10)},,,\n")
    await setup(client, headers, "")
    case_id = await add_case(session_maker, user_id, 1, serial_number="SN-1", product_name="Printer")

    case = await recheck(client, headers, case_id)

    assert case["purchase_date"] is None and case["proof_of_purchase"] is False
    assert case["warranty_status"] == "Insufficient Information"


async def test_case_without_serial_number_ignores_the_registry(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await setup(client, headers, f"SN-1,Printer,,{days_ago(10)},,,\n")
    case_id = await add_case(session_maker, user_id, 1, product_name="Printer", purchase_date=date.today() - timedelta(days=10))

    case = await recheck(client, headers, case_id)

    assert all("registry" not in reason for reason in case["warranty_reasons"])
