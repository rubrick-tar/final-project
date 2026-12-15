from datetime import date, timedelta

import pytest

from app.services import sales as sales_service
from tests.test_emails import OTHER, register_and_login

USER = {"email": "sales@example.com", "password": "LongEnough123", "full_name": "Sales User"}
HEADER = "serial_number,product,model,sold_on,channel,order_number,customer_email\n"


async def upload(client, headers, content, dry_run=False):
    return await client.post("/api/sales-records/import", json={"content": content, "dry_run": dry_run}, headers=headers)


async def listing(client, headers, **params):
    return (await client.get("/api/sales-records", params=params, headers=headers)).json()


async def test_sales_endpoints_require_authentication(client):
    assert (await client.get("/api/sales-records")).status_code == 401
    assert (await client.post("/api/sales-records/import", json={"content": "x"})).status_code == 401


async def test_import_creates_records_and_lists_them(client):
    _, headers = await register_and_login(client, USER)
    content = HEADER + "SN-100,Laser printer,HL-1110,2026-03-15,web shop,A-1,Buyer@Example.com\nSN-200,Kettle,,02.04.2026,,,\n"

    result = await upload(client, headers, content)
    page = await listing(client, headers)

    assert result.status_code == 200
    assert (result.json()["created"], result.json()["updated"], result.json()["errors"]) == (2, 0, [])
    assert page["total"] == 2
    first = next(item for item in page["items"] if item["serial_number"] == "SN-100")
    assert (first["product"], first["model"], first["sold_on"], first["channel"]) == ("Laser printer", "HL-1110", "2026-03-15", "web shop")
    assert first["customer_email"] == "buyer@example.com"
    second = next(item for item in page["items"] if item["serial_number"] == "SN-200")
    assert (second["sold_on"], second["model"], second["customer_email"]) == ("2026-04-02", None, None)


async def test_import_accepts_semicolons_bom_and_missing_optional_columns(client):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, "﻿serial_number;product;sold_on\nA1;Phone;2026-01-10\n")

    assert result.status_code == 200 and result.json()["created"] == 1


async def test_reimport_updates_by_normalised_serial_number(client):
    _, headers = await register_and_login(client, USER)
    await upload(client, headers, HEADER + "SN-100,Printer,,2026-03-15,,,\n")

    result = await upload(client, headers, HEADER + "sn 100,Laser printer,HL-1,2026-03-16,,,\n")
    page = await listing(client, headers)

    assert (result.json()["created"], result.json()["updated"]) == (0, 1)
    assert page["total"] == 1
    assert (page["items"][0]["product"], page["items"][0]["sold_on"]) == ("Laser printer", "2026-03-16")


async def test_dry_run_reports_without_saving(client):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, HEADER + "SN-1,Printer,,2026-03-15,,,\n", dry_run=True)

    assert result.json()["dry_run"] is True and result.json()["created"] == 1
    assert (await listing(client, headers))["total"] == 0


async def test_bad_rows_are_reported_and_good_rows_still_saved(client):
    _, headers = await register_and_login(client, USER)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    content = HEADER + "\n".join(
        [
            "OK-1,Printer,,2026-03-15,,,",
            ",Printer,,2026-03-15,,,",
            "BAD-DATE,Printer,,15/03/2026,,,",
            f"FUTURE,Printer,,{tomorrow},,,",
            "BAD-MAIL,Printer,,2026-03-15,,,not-an-email",
            "NO-PRODUCT,,,2026-03-15,,,",
            "OK-1,Printer again,,2026-03-16,,,",
            "LONG," + "P" * 256 + ",,2026-03-15,,,",
        ]
    )

    result = (await upload(client, headers, content)).json()

    assert result["created"] == 1
    assert [error["row"] for error in result["errors"]] == [3, 4, 5, 6, 7, 8, 9]
    assert (await listing(client, headers))["total"] == 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "The file is empty"),
        ("   \n", "The file is empty"),
        ("serial_number,product\nA,B\n", "Missing columns: sold_on"),
        ("name,age\nA,1\n", "Missing columns: serial_number, product, sold_on"),
    ],
)
async def test_invalid_files_are_rejected(client, content, message):
    _, headers = await register_and_login(client, USER)

    result = await upload(client, headers, content)

    assert result.status_code == 422 and result.json()["detail"] == message


async def test_file_size_and_row_limits(client, monkeypatch):
    from app.services import csv_import

    _, headers = await register_and_login(client, USER)
    monkeypatch.setattr(csv_import, "MAX_ROWS", 2)
    rows = HEADER + "A1,P,,2026-01-01,,,\nA2,P,,2026-01-01,,,\nA3,P,,2026-01-01,,,\n"
    assert (await upload(client, headers, rows)).json()["detail"] == "Too many rows, the limit is 2"

    monkeypatch.setattr(csv_import, "MAX_CHARS", 10)
    assert (await upload(client, headers, rows)).json()["detail"] == "The file is too large"


async def test_record_cap_is_enforced(client, monkeypatch):
    _, headers = await register_and_login(client, USER)
    monkeypatch.setattr(sales_service, "MAX_RECORDS", 1)
    await upload(client, headers, HEADER + "A1,P,,2026-01-01,,,\n")

    result = await upload(client, headers, HEADER + "A2,P,,2026-01-01,,,\n")

    assert result.status_code == 409
    assert (await upload(client, headers, HEADER + "A1,Q,,2026-01-02,,,\n")).status_code == 200


async def test_search_and_pagination(client):
    _, headers = await register_and_login(client, USER)
    rows = "".join(f"SN-{index:03d},Printer,,2026-03-{index % 28 + 1:02d},,ORD-{index},\n" for index in range(5))
    await upload(client, headers, HEADER + rows + "KT-1,Kettle,,2026-03-01,,,\n")

    assert (await listing(client, headers, q="kettle"))["total"] == 1
    assert (await listing(client, headers, q="ord-3"))["total"] == 1
    assert (await listing(client, headers, q="%"))["total"] == 0
    page = await listing(client, headers, limit=2, offset=4)
    assert page["total"] == 6 and len(page["items"]) == 2


async def test_records_are_isolated_between_users(client):
    _, mine = await register_and_login(client, USER)
    _, theirs = await register_and_login(client, OTHER)
    await upload(client, mine, HEADER + "SN-1,Printer,,2026-03-15,,,\n")
    record_id = (await listing(client, mine))["items"][0]["id"]

    assert (await listing(client, theirs))["total"] == 0
    assert (await client.delete(f"/api/sales-records/{record_id}", headers=theirs)).status_code == 404
    other = await upload(client, theirs, HEADER + "SN-1,Kettle,,2026-04-01,,,\n")
    assert other.json()["created"] == 1
    assert (await listing(client, mine))["items"][0]["product"] == "Printer"


async def test_delete_record(client):
    _, headers = await register_and_login(client, USER)
    await upload(client, headers, HEADER + "SN-1,Printer,,2026-03-15,,,\n")
    record_id = (await listing(client, headers))["items"][0]["id"]

    assert (await client.delete(f"/api/sales-records/{record_id}", headers=headers)).status_code == 204
    assert (await client.delete(f"/api/sales-records/{record_id}", headers=headers)).status_code == 404
    assert (await listing(client, headers))["total"] == 0
