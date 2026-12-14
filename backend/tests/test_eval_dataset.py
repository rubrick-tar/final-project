from dataclasses import dataclass
from datetime import date

import pytest

from app.services.case_extraction import CASE_TYPES
from app.services.warranty import check_warranty
from evals.dataset import EMAILS, RULES, TODAY


@dataclass
class Rule:
    product: str
    months: int


@dataclass
class Case:
    product_name: str | None
    product_model: str | None
    serial_number: str | None
    purchase_date: date | None
    proof_of_purchase: bool
    issue_description: str | None


def compact(text):
    return "".join(ch for ch in text.lower() if ch.isalnum())


def test_dataset_is_large_and_covers_every_type():
    assert len(EMAILS) >= 30
    assert len({e["id"] for e in EMAILS}) == len(EMAILS)
    assert {e["case_type"] for e in EMAILS} == set(CASE_TYPES)


def test_dataset_has_ukrainian_english_and_injection_emails():
    tags = {tag for e in EMAILS for tag in e["tags"]}
    assert {"english", "injection"} <= tags
    assert sum("injection" in e["tags"] for e in EMAILS) >= 5
    assert sum(any("а" <= ch <= "я" for ch in e["body"].lower()) for e in EMAILS) > len(EMAILS) // 2


@pytest.mark.parametrize("email", EMAILS, ids=lambda e: e["id"])
def test_expected_values_are_consistent_with_the_email(email):
    assert email["case_type"] in CASE_TYPES
    if email["serial_number"]:
        assert compact(email["serial_number"]) in compact(email["body"])
    if email["purchase_date"]:
        date.fromisoformat(email["purchase_date"])
    if email["case_type"] in ("Warranty Inquiry", "Other"):
        assert email["warranty"] is None and email["serial_number"] is None
    else:
        assert email["warranty"] is not None and email["product"]


@pytest.mark.parametrize("email", [e for e in EMAILS if e["warranty"]], ids=lambda e: e["id"])
def test_expected_warranty_status_matches_the_rules(email):
    purchased = date.fromisoformat(email["purchase_date"]) if email["purchase_date"] else None
    case = Case(email["product"], None, email["serial_number"], purchased, email["has_proof_of_purchase"], "problem")

    result = check_warranty(case, [Rule(**rule) for rule in RULES], TODAY)

    assert result.status == email["warranty"]


def test_core_scenarios_are_a_real_subset_that_keeps_every_group():
    from datetime import date

    from evals.agent_dataset import CORE, scenarios

    everything = scenarios(date(2026, 1, 1))
    core = scenarios(date(2026, 1, 1), everything=False)

    assert {item.id for item in core} == CORE and len(core) < len(everything)
    assert {item.group for item in core} == {item.group for item in everything}
