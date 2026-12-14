import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WarrantyRule
from app.services.csv_import import RowError, read_rows

COLUMNS = ("product", "months")
MAX_RULES = 200


class TooManyRules(Exception):
    pass


def _validate(values: dict[str, str]) -> tuple[dict, str | None]:
    product = values["product"]
    if not product:
        return {}, "product is empty"
    if len(product) > 255:
        return {}, "product is longer than 255 characters"
    if not values["months"].isdigit() or not 1 <= int(values["months"]) <= 120:
        return {}, "months must be a whole number from 1 to 120"
    return {"product": product, "months": int(values["months"])}, None


async def import_rules(
    db: AsyncSession, user_id: uuid.UUID, content: str, dry_run: bool
) -> tuple[int, int, list[RowError]]:
    rows = read_rows(content, COLUMNS, COLUMNS)
    errors: list[RowError] = []
    parsed: dict[str, dict] = {}
    for number, values in rows:
        rule, problem = _validate(values)
        if problem:
            errors.append(RowError(number, problem))
        elif rule["product"].lower() in parsed:
            errors.append(RowError(number, "Duplicate product in the file"))
        else:
            parsed[rule["product"].lower()] = rule
    existing = {
        rule.product.lower(): rule
        for rule in (await db.execute(select(WarrantyRule).where(WarrantyRule.user_id == user_id))).scalars()
    }
    created = sum(1 for key in parsed if key not in existing)
    if len(existing) + created > MAX_RULES:
        raise TooManyRules
    if not dry_run:
        for key, rule in parsed.items():
            if key in existing:
                existing[key].product = rule["product"]
                existing[key].months = rule["months"]
            else:
                db.add(WarrantyRule(user_id=user_id, **rule))
        await db.commit()
    return created, len(parsed) - created, errors
