import re
import uuid
from datetime import date

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SaleRecord
from app.services.csv_import import RowError, parse_date, read_rows

COLUMNS = ("serial_number", "product", "model", "sold_on", "channel", "order_number", "customer_email")
REQUIRED = ("serial_number", "product", "sold_on")
LIMITS = {"serial_number": 128, "product": 255, "model": 255, "channel": 64, "order_number": 64, "customer_email": 255}
MAX_RECORDS = 50_000
EMAIL = TypeAdapter(EmailStr)


class TooManyRecords(Exception):
    pass


def compact(text: str) -> str:
    return re.sub(r"[\s\-_./]", "", text).lower()


def _validate(values: dict[str, str], today: date) -> tuple[dict, str | None]:
    for name, limit in LIMITS.items():
        if len(values[name]) > limit:
            return {}, f"{name} is longer than {limit} characters"
    if not compact(values["serial_number"]):
        return {}, "serial_number is empty"
    if not values["product"]:
        return {}, "product is empty"
    sold_on = parse_date(values["sold_on"])
    if sold_on is None:
        return {}, "sold_on must look like 2026-03-15 or 15.03.2026"
    if sold_on > today:
        return {}, "sold_on is in the future"
    email = None
    if values["customer_email"]:
        try:
            email = str(EMAIL.validate_python(values["customer_email"])).lower()
        except ValidationError:
            return {}, "customer_email is not a valid address"
    return {
        "serial_number": values["serial_number"],
        "serial_key": compact(values["serial_number"]),
        "product": values["product"],
        "model": values["model"] or None,
        "sold_on": sold_on,
        "channel": values["channel"] or None,
        "order_number": values["order_number"] or None,
        "customer_email": email,
    }, None


async def import_sales(
    db: AsyncSession, user_id: uuid.UUID, content: str, today: date, dry_run: bool
) -> tuple[int, int, list[RowError]]:
    rows = read_rows(content, COLUMNS, REQUIRED)
    errors: list[RowError] = []
    parsed: dict[str, dict] = {}
    for number, values in rows:
        record, problem = _validate(values, today)
        if problem:
            errors.append(RowError(number, problem))
        elif record["serial_key"] in parsed:
            errors.append(RowError(number, "Duplicate serial number in the file"))
        else:
            parsed[record["serial_key"]] = record
    existing = {
        record.serial_key: record
        for record in (
            await db.execute(select(SaleRecord).where(SaleRecord.user_id == user_id, SaleRecord.serial_key.in_(list(parsed))))
        ).scalars()
    }
    created = len(parsed) - len(existing)
    total = await db.scalar(select(func.count()).select_from(SaleRecord).where(SaleRecord.user_id == user_id))
    if total + created > MAX_RECORDS:
        raise TooManyRecords
    if not dry_run:
        for key, record in parsed.items():
            if key in existing:
                for name, value in record.items():
                    setattr(existing[key], name, value)
            else:
                db.add(SaleRecord(user_id=user_id, **record))
        await db.commit()
    return created, len(existing), errors
