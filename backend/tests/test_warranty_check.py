from dataclasses import dataclass
from datetime import date

import pytest

from app.services.warranty import add_months, check_warranty, missing_info

TODAY = date(2026, 6, 15)


@dataclass
class Case:
    product_name: str | None = "Laser Printer"
    product_model: str | None = "LP-200"
    serial_number: str | None = "SN-1"
    purchase_date: date | None = date(2026, 1, 10)
    proof_of_purchase: bool = True
    issue_description: str | None = "Paper jams"


@dataclass
class Rule:
    product: str
    months: int


RULES = [Rule("Printer", 24), Rule("Laptop", 12)]


@pytest.mark.parametrize(
    "start, months, expected",
    [
        (date(2026, 1, 31), 1, date(2026, 2, 28)),
        (date(2024, 2, 29), 12, date(2025, 2, 28)),
        (date(2026, 11, 15), 3, date(2027, 2, 15)),
        (date(2026, 5, 10), 24, date(2028, 5, 10)),
    ],
)
def test_add_months_clamps_to_month_end(start, months, expected):
    assert add_months(start, months) == expected


def test_missing_info_lists_every_absent_field():
    case = Case(serial_number=" ", purchase_date=None, proof_of_purchase=False, product_model=None, issue_description="")

    assert missing_info(case) == ["serial_number", "purchase_date", "proof_of_purchase", "product_model", "issue_description"]
    assert missing_info(Case()) == []


def test_complete_case_inside_the_warranty_is_potentially_eligible():
    result = check_warranty(Case(), RULES, TODAY)

    assert result.status == "Potentially Eligible"
    assert "2028-01-10" in result.reasons[0] and result.missing == []


def test_warranty_ends_on_the_last_day_and_expires_after_it():
    last_day = Case(purchase_date=date(2024, 6, 15))
    after = Case(purchase_date=date(2024, 6, 14))

    assert check_warranty(last_day, RULES, TODAY).status == "Potentially Eligible"
    expired = check_warranty(after, RULES, TODAY)
    assert expired.status == "Expired" and "2026-06-14" in expired.reasons[0]


def test_missing_purchase_date_means_insufficient_information():
    result = check_warranty(Case(purchase_date=None), RULES, TODAY)

    assert result.status == "Insufficient Information" and "purchase_date" in result.missing


def test_missing_serial_or_proof_inside_warranty_means_insufficient_information():
    result = check_warranty(Case(serial_number=None, proof_of_purchase=False), RULES, TODAY)

    assert result.status == "Insufficient Information"
    assert "serial number" in result.reasons[1] and "proof of purchase" in result.reasons[1]


def test_expired_warranty_is_reported_even_when_other_data_is_missing():
    result = check_warranty(Case(purchase_date=date(2020, 1, 1), serial_number=None), RULES, TODAY)

    assert result.status == "Expired" and result.missing == ["serial_number"]


def test_unknown_product_or_no_rules_requires_manual_review():
    assert check_warranty(Case(product_name="Toaster", product_model="T1"), RULES, TODAY).status == "Requires Manual Review"
    assert check_warranty(Case(), [], TODAY).status == "Requires Manual Review"


def test_equally_specific_rules_with_different_months_require_manual_review():
    rules = [Rule("Printer", 24), Rule("Scanner", 12)]
    result = check_warranty(Case(product_name="Printer Scanner"), rules, TODAY)

    assert result.status == "Requires Manual Review" and "Scanner" in result.reasons[0]


def test_the_more_specific_rule_wins():
    rules = [Rule("Printer", 24), Rule("Laser Printer", 36)]
    result = check_warranty(Case(purchase_date=date(2024, 1, 10)), rules, TODAY)

    assert result.status == "Potentially Eligible" and "36-month" in result.reasons[0]


def test_a_rule_naming_the_exact_model_wins():
    rules = [Rule("Printer", 24), Rule("Laser Printer LP-200", 12)]
    result = check_warranty(Case(purchase_date=date(2024, 1, 10)), rules, TODAY)

    assert result.status == "Expired" and "12-month" in result.reasons[0]


def test_matching_rules_with_the_same_months_are_not_a_conflict():
    rules = [Rule("Printer", 24), Rule("Laser Printer", 24)]

    assert check_warranty(Case(), rules, TODAY).status == "Potentially Eligible"


def test_a_rule_found_inside_the_product_beats_a_longer_rule_that_only_contains_it():
    rules = [Rule("Printer", 24), Rule("Laser Printer LP-200 Pro", 6)]

    assert "24-month" in check_warranty(Case(), rules, TODAY).reasons[0]


def test_a_longer_rule_is_used_when_nothing_matches_inside_the_product():
    result = check_warranty(Case(product_name="Printer", product_model=None), [Rule("Printer HP", 18)], TODAY)

    assert "18-month" in result.reasons[0]


def test_rule_matching_ignores_case_and_uses_the_model_too():
    assert check_warranty(Case(product_name=None, product_model="LP-200 printer"), RULES, TODAY).status == "Potentially Eligible"
    assert check_warranty(Case(product_name="PRINTER"), [Rule("printer", 24)], TODAY).status == "Potentially Eligible"


def test_future_purchase_date_requires_manual_review():
    assert check_warranty(Case(purchase_date=date(2026, 7, 1)), RULES, TODAY).status == "Requires Manual Review"


def test_case_without_a_product_is_insufficient():
    result = check_warranty(Case(product_name=None, product_model=None), RULES, TODAY)

    assert result.status == "Insufficient Information" and "product_model" in result.missing
