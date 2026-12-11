import pytest

from tests.test_emails import OTHER, register_and_login

USER = {"email": "rules@example.com", "password": "LongEnough123", "full_name": "Rules User"}


async def create(client, headers, product="Printers", months=24):
    return await client.post("/api/warranty-rules", json={"product": product, "months": months}, headers=headers)


async def test_rules_require_authentication(client):
    assert (await client.get("/api/warranty-rules")).status_code == 401
    assert (await client.post("/api/warranty-rules", json={"product": "a", "months": 1})).status_code == 401


async def test_create_and_list_rules_sorted_by_product(client):
    _, headers = await register_and_login(client, USER)

    created = await create(client, headers, "  Printers  ", 24)
    await create(client, headers, "Laptops", 12)
    listed = await client.get("/api/warranty-rules", headers=headers)

    assert created.status_code == 201 and created.json()["product"] == "Printers"
    assert [(rule["product"], rule["months"]) for rule in listed.json()] == [("Laptops", 12), ("Printers", 24)]


@pytest.mark.parametrize("body", [{"product": "", "months": 12}, {"product": "   ", "months": 12},
                                  {"product": "A", "months": 0}, {"product": "A", "months": 121},
                                  {"product": "A" * 256, "months": 12}, {"product": "A"}])
async def test_invalid_rules_are_rejected(client, body):
    _, headers = await register_and_login(client, USER)

    assert (await client.post("/api/warranty-rules", json=body, headers=headers)).status_code == 422


async def test_duplicate_product_is_rejected_case_insensitively(client):
    _, headers = await register_and_login(client, USER)
    await create(client, headers, "Printers")

    assert (await create(client, headers, "PRINTERS", 6)).status_code == 409


async def test_delete_rule_and_missing_rule(client):
    _, headers = await register_and_login(client, USER)
    rule_id = (await create(client, headers)).json()["id"]

    assert (await client.delete(f"/api/warranty-rules/{rule_id}", headers=headers)).status_code == 204
    assert (await client.delete(f"/api/warranty-rules/{rule_id}", headers=headers)).status_code == 404
    assert (await client.get("/api/warranty-rules", headers=headers)).json() == []


async def test_rules_are_isolated_between_users(client):
    _, mine = await register_and_login(client, USER)
    _, theirs = await register_and_login(client, OTHER)
    rule_id = (await create(client, mine)).json()["id"]

    assert (await client.get("/api/warranty-rules", headers=theirs)).json() == []
    assert (await client.delete(f"/api/warranty-rules/{rule_id}", headers=theirs)).status_code == 404
    assert len((await client.get("/api/warranty-rules", headers=mine)).json()) == 1
    assert (await create(client, theirs)).status_code == 201
