import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SaleRecord, WarrantyRule
from app.services.rules_import import MAX_RULES, TooManyRules, _validate
from app.services.sales import MAX_RECORDS
from app.services.warranty import add_months, find_rule

MAX_PAIRS = 2000
MAX_GROUPS = 20
MAX_NEW_RULES = 20
MAX_FORECAST_DAYS = 365


@dataclass
class Resolution:
    months: int | None
    conflict: bool


def resolve(product: str, model: str | None, rules: list[WarrantyRule]) -> Resolution:
    matches = find_rule(SimpleNamespace(product_name=product, product_model=model), rules)
    terms = {rule.months for rule in matches}
    return Resolution(next(iter(terms)) if len(terms) == 1 else None, len(terms) > 1)


async def rule_gaps(db: AsyncSession, user_id: uuid.UUID, rules: list[WarrantyRule]) -> dict:
    count = func.count()
    pairs = (
        await db.execute(
            select(SaleRecord.product, SaleRecord.model, count)
            .where(SaleRecord.user_id == user_id)
            .group_by(SaleRecord.product, SaleRecord.model)
            .order_by(count.desc(), SaleRecord.product, SaleRecord.model)
            .limit(MAX_PAIRS)
        )
    ).all()
    total = covered = 0
    gaps: dict[str, dict] = {}
    for product, model, units in pairs:
        total += units
        found = resolve(product, model, rules)
        if found.months is not None:
            covered += units
            continue
        gap = gaps.setdefault(
            product.strip().lower(), {"product": product, "units": 0, "models": [], "reason": "No warranty rule matches"}
        )
        gap["units"] += units
        if found.conflict:
            gap["reason"] = "Several rules match with different terms"
        if model and model not in gap["models"] and len(gap["models"]) < 3:
            gap["models"].append(model)
    ordered = sorted(gaps.values(), key=lambda gap: (-gap["units"], gap["product"]))
    return {
        "units_in_registry": total,
        "units_with_rule": covered,
        "units_without_rule": total - covered,
        "products_without_rule": ordered[:MAX_GROUPS],
        "more_products": max(len(ordered) - MAX_GROUPS, 0),
    }


async def expiry_forecast(
    db: AsyncSession, user_id: uuid.UUID, rules: list[WarrantyRule], today: date, days: int
) -> dict:
    days = max(1, min(days, MAX_FORECAST_DAYS))
    horizon = today + timedelta(days=days)
    count = func.count()
    rows = (
        await db.execute(
            select(SaleRecord.product, SaleRecord.model, SaleRecord.sold_on, count)
            .where(SaleRecord.user_id == user_id)
            .group_by(SaleRecord.product, SaleRecord.model, SaleRecord.sold_on)
            .limit(MAX_RECORDS)
        )
    ).all()
    terms: dict[tuple, int | None] = {}
    groups: dict[tuple, dict] = {}
    unknown = 0
    for product, model, sold_on, units in rows:
        key = (product.strip().lower(), (model or "").strip().lower())
        if key not in terms:
            terms[key] = resolve(product, model, rules).months
        if terms[key] is None:
            unknown += units
            continue
        ends = add_months(sold_on, terms[key])
        if not today <= ends <= horizon:
            continue
        group = groups.setdefault(
            key, {"product": product, "model": model, "units": 0, "first_ends": ends, "last_ends": ends}
        )
        group["units"] += units
        group["first_ends"] = min(group["first_ends"], ends)
        group["last_ends"] = max(group["last_ends"], ends)
    ordered = sorted(groups.values(), key=lambda group: (-group["units"], group["product"], group["model"] or ""))
    return {
        "from": today.isoformat(),
        "to": horizon.isoformat(),
        "units_ending": sum(group["units"] for group in ordered),
        "by_product_and_model": [
            {**group, "first_ends": group["first_ends"].isoformat(), "last_ends": group["last_ends"].isoformat()}
            for group in ordered[:MAX_GROUPS]
        ],
        "more_groups": max(len(ordered) - MAX_GROUPS, 0),
        "units_not_forecast_without_a_single_rule": unknown,
    }


async def add_rules(db: AsyncSession, user_id: uuid.UUID, items: list[dict]) -> tuple[list[str], list[str]]:
    existing = {
        rule.product.lower()
        for rule in (await db.execute(select(WarrantyRule).where(WarrantyRule.user_id == user_id))).scalars()
    }
    added, skipped = [], []
    for item in items:
        rule, problem = _validate({"product": str(item.get("product", "")).strip(), "months": str(item.get("months", ""))})
        name = str(item.get("product", "")).strip()
        if problem or rule["product"].lower() in existing:
            skipped.append(name)
            continue
        if len(existing) >= MAX_RULES:
            raise TooManyRules
        existing.add(rule["product"].lower())
        db.add(WarrantyRule(user_id=user_id, **rule))
        added.append(rule["product"])
    return added, skipped
