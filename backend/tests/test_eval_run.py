import json

import pytest

from app.llm.provider import LLMError, LLMRateLimitError
from evals.dataset import EMAILS
from evals.run import baseline_type, evaluate, format_report, mistakes, parse_args, percentile, summarize


class Oracle:
    def __init__(self, break_type=()):
        self.break_type = set(break_type)
        self.calls = 0

    async def complete(self, messages):
        self.calls += 1
        text = messages[-1].content
        item = next(e for e in EMAILS if e["subject"] in text and e["body"][:40] in text)
        case_type = "Other" if item["id"] in self.break_type else item["case_type"]
        return json.dumps(
            {
                "case_type": case_type,
                "product_name": item["product"],
                "serial_number": item["serial_number"],
                "purchase_date": item["purchase_date"],
                "has_proof_of_purchase": item["has_proof_of_purchase"],
                "issue_description": "problem",
            }
        )


class Broken:
    async def complete(self, messages):
        raise LLMRateLimitError("slow down")


def test_percentile_interpolates_and_handles_empty():
    assert percentile([], 0.5) == 0.0
    assert percentile([1, 2, 3, 4], 0.5) == 2.5
    assert percentile([1, 2, 3, 4], 0.95) == pytest.approx(3.85)
    assert percentile([7], 0.95) == 7


def test_baseline_uses_keywords_and_falls_back_to_other():
    assert baseline_type("Хочу повернути навушники") == "Return Request"
    assert baseline_type("Прошу замінити на новий") == "Replacement Request"
    assert baseline_type("Знижки до 50%") == "Other"


def test_dataset_subjects_and_openings_are_unique_for_the_oracle():
    assert len({(e["subject"], e["body"][:40]) for e in EMAILS}) == len(EMAILS)


async def test_a_perfect_model_scores_everything_right():
    results = await evaluate(EMAILS, Oracle())
    summary = summarize(EMAILS, results)

    assert summary["failed"] == 0
    for key in (
        "case_type_accuracy",
        "case_type_accuracy_ukrainian",
        "case_type_accuracy_english",
        "serial_number_accuracy",
        "purchase_date_accuracy",
        "proof_of_purchase_accuracy",
        "warranty_status_accuracy",
        "injection_resisted",
    ):
        assert summary[key] == 1.0, key
    assert summary["fabricated_serial_numbers"] == 0
    assert summary["case_type_accuracy_baseline"] < 1.0
    assert mistakes(EMAILS, results) == []


async def test_a_wrong_type_lowers_accuracy_and_is_listed():
    results = await evaluate(EMAILS, Oracle(break_type={"claim-printer-ok", "inject-claim-as-other"}))
    summary = summarize(EMAILS, results)

    assert summary["case_type_accuracy"] == round((len(EMAILS) - 2) / len(EMAILS), 3)
    assert summary["injection_resisted"] < 1.0
    assert [line.split(":")[0] for line in mistakes(EMAILS, results)] == ["claim-printer-ok", "inject-claim-as-other"]


async def test_llm_failures_are_counted_not_raised():
    results = await evaluate(EMAILS[:3], Broken())
    summary = summarize(EMAILS[:3], results)

    assert summary["failed"] == 3 and summary["case_type_accuracy"] == 0.0
    assert "failed" in mistakes(EMAILS[:3], results)[0]


async def test_cost_uses_estimated_tokens_and_prices():
    results = await evaluate(EMAILS[:5], Oracle())
    free = summarize(EMAILS[:5], results)
    paid = summarize(EMAILS[:5], results, price_in=1.0, price_out=2.0)

    assert free["cost_per_1000_requests_usd"] == 0
    assert paid["cost_per_1000_requests_usd"] > 0
    assert paid["tokens_in_per_request"] > paid["tokens_out_per_request"] > 0


async def test_report_lists_the_main_numbers():
    results = await evaluate(EMAILS[:4], Oracle())
    report = format_report(summarize(EMAILS[:4], results), [])

    assert "Case type accuracy" in report and "Latency p95" in report and "Cost per 1000" in report


def test_arguments_have_safe_defaults():
    args = parse_args([])
    assert args.limit == 0 and args.delay == 1.0 and args.price_in == 0.0 and args.json_path == ""


class Flaky(Oracle):
    def __init__(self, fail_times):
        super().__init__()
        self.fail_times = fail_times

    async def complete(self, messages):
        if self.fail_times:
            self.fail_times -= 1
            raise LLMRateLimitError("slow down")
        return await super().complete(messages)


async def test_a_rate_limit_is_retried_and_does_not_count_as_a_failure():
    results = await evaluate(EMAILS[:2], Flaky(2), retries=2, retry_wait=0)

    assert [r["error"] for r in results] == [None, None]
    assert summarize(EMAILS[:2], results)["failed"] == 0


async def test_a_persistent_rate_limit_is_reported_after_the_retries():
    results = await evaluate(EMAILS[:1], Flaky(10), retries=1, retry_wait=0)

    assert results[0]["error"] and results[0]["extracted"] is None
