import calendar
from dataclasses import dataclass, field
from datetime import date
from typing import Literal, Protocol

WarrantyStatus = Literal["Potentially Eligible", "Expired", "Insufficient Information", "Requires Manual Review"]

MISSING_LABELS = {
    "serial_number": "Serial number",
    "purchase_date": "Purchase date",
    "proof_of_purchase": "Proof of purchase",
    "product_model": "Product model",
    "issue_description": "Issue description",
}


class CaseFields(Protocol):
    product_name: str | None
    product_model: str | None
    serial_number: str | None
    purchase_date: date | None
    proof_of_purchase: bool
    issue_description: str | None


class RuleFields(Protocol):
    product: str
    months: int


@dataclass
class WarrantyResult:
    status: WarrantyStatus
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def add_months(start: date, months: int) -> date:
    index = start.month - 1 + months
    year, month = start.year + index // 12, index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def missing_info(case: CaseFields) -> list[str]:
    checks = {
        "serial_number": bool((case.serial_number or "").strip()),
        "purchase_date": case.purchase_date is not None,
        "proof_of_purchase": case.proof_of_purchase,
        "product_model": bool((case.product_model or "").strip()),
        "issue_description": bool((case.issue_description or "").strip()),
    }
    return [key for key, present in checks.items() if not present]


def _product_text(case: CaseFields) -> str:
    return f"{case.product_name or ''} {case.product_model or ''}".strip().lower()


def find_rule(case: CaseFields, rules: list[RuleFields]) -> list[RuleFields]:
    text = _product_text(case)
    if not text:
        return []
    name = (case.product_name or "").strip().lower()
    inside = [rule for rule in rules if rule.product.strip().lower() in text]
    matches = inside or [rule for rule in rules if name and name in rule.product.strip().lower()]
    longest = max((len(rule.product.strip()) for rule in matches), default=0)
    return [rule for rule in matches if len(rule.product.strip()) == longest]


def check_warranty(case: CaseFields, rules: list[RuleFields], today: date) -> WarrantyResult:
    missing = missing_info(case)
    if not _product_text(case):
        return WarrantyResult("Insufficient Information", ["The product is not specified."], missing)
    if case.purchase_date is None:
        return WarrantyResult("Insufficient Information", ["The purchase date is not known."], missing)
    if case.purchase_date > today:
        return WarrantyResult("Requires Manual Review", ["The purchase date is in the future."], missing)

    matches = find_rule(case, rules)
    if not matches:
        return WarrantyResult("Requires Manual Review", ["No warranty rule matches this product."], missing)
    if len({rule.months for rule in matches}) > 1:
        names = ", ".join(sorted(rule.product for rule in matches))
        return WarrantyResult("Requires Manual Review", [f"Several warranty rules match this product: {names}."], missing)

    months = matches[0].months
    expires = add_months(case.purchase_date, months)
    if today > expires:
        return WarrantyResult("Expired", [f"The {months}-month warranty ended on {expires.isoformat()}."], missing)

    reasons = [f"Purchased {case.purchase_date.isoformat()}; the {months}-month warranty lasts until {expires.isoformat()}."]
    gaps = [MISSING_LABELS[key] for key in ("serial_number", "proof_of_purchase") if key in missing]
    if gaps:
        reasons.append(f"Still needed: {', '.join(gaps).lower()}.")
        return WarrantyResult("Insufficient Information", reasons, missing)
    return WarrantyResult("Potentially Eligible", reasons, missing)
