import pytest

from app.services import rules_import
from tests.test_emails import OTHER, register_and_login

USER = {"email": "rulescsv@example.com", "password": "LongEnough123", "full_name": "Rules Csv"}


async def upload(client, headers, content, dry_run=False):
    return await client.post("/api/warranty-rules/import", json={"content": content, "dry_run": dry_run}, headers=headers)


async def rules(client, headers):
    return [(rule["product"], rule["months"]) for rule in (await client.get("/api/warranty-rules", headers=headers)).json()]


async def test_import_requires_authentication(client):
    assert (await client.post("/api/warranty-rules/import", json={"content": "product,months"})).status_code == 401


async def test_import_creates_rules(client):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, "product,months\nPrinter,24\n  Laptop , 12 \n")

    assert result.status_code == 200
    assert (result.json()["created"], result.json()["updated"], result.json()["errors"]) == (2, 0, [])
    assert await rules(client, headers) == [("Laptop", 12), ("Printer", 24)]


async def test_import_accepts_semicolons_bom_and_extra_columns(client):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, "﻿Product;Months;Note\nKettle;6;Art. 1\n")

    assert result.json()["created"] == 1
    assert await rules(client, headers) == [("Kettle", 6)]


async def test_import_updates_existing_rules_without_duplicates(client):
    _, headers = await register_and_login(client, USER)
    await client.post("/api/warranty-rules", json={"product": "Printer", "months": 6}, headers=headers)

    result = await upload(client, headers, "product,months\nPRINTER,36\nPhone,24\n")

    assert (result.json()["created"], result.json()["updated"]) == (1, 1)
    assert sorted(await rules(client, headers)) == [("PRINTER", 36), ("Phone", 24)]


async def test_dry_run_reports_without_saving(client):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, "product,months\nPrinter,24\n", dry_run=True)

    assert result.json()["dry_run"] is True and result.json()["created"] == 1
    assert await rules(client, headers) == []


async def test_bad_rows_are_reported_and_good_rows_saved(client):
    _, headers = await register_and_login(client, USER)
    content = "product,months\n" + "\n".join(
        ["Printer,24", ",12", "Laptop,0", "Phone,121", "Tablet,abc", "Kettle,1.5", "printer,6", "Long" + "x" * 256 + ",12"]
    )

    result = (await upload(client, headers, content)).json()

    assert result["created"] == 1
    assert [error["row"] for error in result["errors"]] == [3, 4, 5, 6, 7, 8, 9]
    assert await rules(client, headers) == [("Printer", 24)]


@pytest.mark.parametrize(
    ("content", "message"),
    [("", "The file is empty"), ("product\nPrinter\n", "Missing columns: months"), ("a,b\n1,2\n", "Missing columns: product, months")],
)
async def test_invalid_files_are_rejected(client, content, message):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, content)

    assert result.status_code == 422 and result.json()["detail"] == message


async def test_rule_cap_is_enforced_and_nothing_is_saved(client, monkeypatch):
    _, headers = await register_and_login(client, USER)
    monkeypatch.setattr(rules_import, "MAX_RULES", 2)
    await client.post("/api/warranty-rules", json={"product": "Printer", "months": 24}, headers=headers)

    over = await upload(client, headers, "product,months\nLaptop,12\nPhone,12\n")
    within = await upload(client, headers, "product,months\nPrinter,36\nLaptop,12\n")

    assert over.status_code == 409
    assert within.status_code == 200
    assert await rules(client, headers) == [("Laptop", 12), ("Printer", 36)]


async def test_import_is_isolated_between_users(client):
    _, mine = await register_and_login(client, USER)
    _, theirs = await register_and_login(client, OTHER)
    await client.post("/api/warranty-rules", json={"product": "Printer", "months": 24}, headers=mine)

    result = await upload(client, theirs, "product,months\nPrinter,6\n")

    assert result.json()["created"] == 1
    assert await rules(client, mine) == [("Printer", 24)]
    assert await rules(client, theirs) == [("Printer", 6)]
