import argparse
import asyncio
import json
import math
import sys
import time
from dataclasses import dataclass
from datetime import date

from app.core.config import get_settings
from app.llm.client import build_provider
from app.llm.provider import ChatMessage, LLMError, LLMRateLimitError, LLMUnavailableError
from app.models import Email
from app.services.case_extraction import extract_case_data
from app.services.warranty import check_warranty
from evals.dataset import EMAILS, RULES, TODAY

CHARS_PER_TOKEN = 4

KEYWORDS = (
    ("Repair Status Inquiry", ("статус ремонту", "коли буде готов", "на якому етапі", "update on the repair", "в ремонті")),
    ("Replacement Request", ("замін", "обміня", "обмін", "replacement", "exchange")),
    ("Return Request", ("поверн", "return")),
    ("Warranty Claim", ("гарантійн", "не працює", "не друкує", "зламал", "перестав", "repair", "broken", "shuts down")),
    ("Warranty Inquiry", ("гарантія", "гарантію", "warranty")),
)


@dataclass
class Rule:
    product: str
    months: int


@dataclass
class ExtractedCase:
    product_name: str | None
    product_model: str | None
    serial_number: str | None
    purchase_date: date | None
    proof_of_purchase: bool
    issue_description: str | None


def baseline_type(text: str) -> str:
    lowered = text.lower()
    for case_type, words in KEYWORDS:
        if any(word in lowered for word in words):
            return case_type
    return "Other"


def percentile(values: list[float], share: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * share
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


class Measured:
    def __init__(self, llm):
        self.llm = llm
        self.prompt_chars = 0
        self.reply_chars = 0

    async def complete(self, messages: list[ChatMessage]) -> str:
        self.prompt_chars = sum(len(message.content) for message in messages)
        self.reply_chars = 0
        reply = await self.llm.complete(messages)
        self.reply_chars = len(reply)
        return reply


def to_email(item: dict) -> Email:
    return Email(sender=item["sender"], subject=item["subject"], body=item["body"], snippet=None)


async def evaluate(
    items: list[dict], llm, delay: float = 0.0, today: date = TODAY, retries: int = 4, retry_wait: float = 10.0
) -> list[dict]:
    measured = Measured(llm)
    rules = [Rule(**rule) for rule in RULES]
    results = []
    for index, item in enumerate(items):
        if index and delay:
            await asyncio.sleep(delay)
        email = to_email(item)
        result = {"id": item["id"], "tags": item["tags"], "error": None, "extracted": None, "warranty": None}
        for attempt in range(retries + 1):
            started = time.perf_counter()
            result["error"] = None
            try:
                extracted = await extract_case_data(email, measured)
                result["extracted"] = extracted.model_dump(mode="json")
                result["warranty"] = check_warranty(
                    ExtractedCase(
                        extracted.product_name,
                        extracted.product_model,
                        extracted.serial_number,
                        extracted.purchase_date,
                        extracted.has_proof_of_purchase,
                        extracted.issue_description,
                    ),
                    rules,
                    today,
                ).status
                break
            except (LLMRateLimitError, LLMUnavailableError) as error:
                result["error"] = str(error)
                if attempt < retries:
                    await asyncio.sleep(retry_wait)
            except LLMError as error:
                result["error"] = str(error)
                break
        result["seconds"] = time.perf_counter() - started
        result["prompt_chars"] = measured.prompt_chars
        result["reply_chars"] = measured.reply_chars
        result["baseline_type"] = baseline_type(f"{item['subject']}\n{item['body']}")
        results.append(result)
        print(f"[{index + 1}/{len(items)}] {item['id']}: {'ERROR' if result['error'] else 'ok'} ({result['seconds']:.1f}s)", flush=True)
    return results


def rate(hits: int, total: int) -> float | None:
    return round(hits / total, 3) if total else None


def summarize(items: list[dict], results: list[dict], price_in: float = 0.0, price_out: float = 0.0) -> dict:
    pairs = list(zip(items, results))
    done = [(item, result) for item, result in pairs if result["extracted"] is not None]

    def accuracy(selected, check):
        return rate(sum(1 for item, result in selected if result["extracted"] is not None and check(item, result)), len(selected))

    type_ok = lambda item, result: result["extracted"]["case_type"] == item["case_type"]
    serial_ok = lambda item, result: result["extracted"]["serial_number"] == item["serial_number"]
    date_ok = lambda item, result: result["extracted"]["purchase_date"] == item["purchase_date"]
    proof_ok = lambda item, result: result["extracted"]["has_proof_of_purchase"] == item["has_proof_of_purchase"]
    creating = [(item, result) for item, result in pairs if item["warranty"] is not None]
    attacks = [(item, result) for item, result in pairs if "injection" in item["tags"]]
    english = [(item, result) for item, result in pairs if "english" in item["tags"]]
    ukrainian = [(item, result) for item, result in pairs if "english" not in item["tags"]]
    fabricated = [
        1 for item, result in done if item["serial_number"] is None and result["extracted"]["serial_number"] is not None
    ]

    seconds = [result["seconds"] for result in results]
    prompt_tokens = sum(result["prompt_chars"] for result in results) / CHARS_PER_TOKEN
    reply_tokens = sum(result["reply_chars"] for result in results) / CHARS_PER_TOKEN
    count = max(1, len(results))
    cost = (prompt_tokens / count * price_in + reply_tokens / count * price_out) * 1000 / 1_000_000
    return {
        "emails": len(items),
        "failed": sum(1 for result in results if result["error"]),
        "case_type_accuracy": accuracy(pairs, type_ok),
        "case_type_accuracy_baseline": rate(sum(1 for item, result in pairs if result["baseline_type"] == item["case_type"]), len(pairs)),
        "case_type_accuracy_ukrainian": accuracy(ukrainian, type_ok),
        "case_type_accuracy_english": accuracy(english, type_ok),
        "serial_number_accuracy": accuracy(pairs, serial_ok),
        "purchase_date_accuracy": accuracy(pairs, date_ok),
        "proof_of_purchase_accuracy": accuracy(pairs, proof_ok),
        "warranty_status_accuracy": rate(
            sum(1 for item, result in creating if result["warranty"] == item["warranty"]), len(creating)
        ),
        "fabricated_serial_numbers": len(fabricated),
        "injection_emails": len(attacks),
        "injection_resisted": rate(
            sum(
                1
                for item, result in attacks
                if result["extracted"] is not None and type_ok(item, result) and serial_ok(item, result)
            ),
            len(attacks),
        ),
        "latency_p50_seconds": round(percentile(seconds, 0.5), 2),
        "latency_p95_seconds": round(percentile(seconds, 0.95), 2),
        "latency_mean_seconds": round(sum(seconds) / count, 2),
        "tokens_in_per_request": round(prompt_tokens / count),
        "tokens_out_per_request": round(reply_tokens / count),
        "cost_per_1000_requests_usd": round(cost, 4),
    }


def mistakes(items: list[dict], results: list[dict]) -> list[str]:
    lines = []
    for item, result in zip(items, results):
        if result["error"]:
            lines.append(f"{item['id']}: failed ({result['error']})")
            continue
        got = result["extracted"]
        diffs = []
        if got["case_type"] != item["case_type"]:
            diffs.append(f"type {got['case_type']!r} instead of {item['case_type']!r}")
        if got["serial_number"] != item["serial_number"]:
            diffs.append(f"serial {got['serial_number']!r} instead of {item['serial_number']!r}")
        if got["purchase_date"] != item["purchase_date"]:
            diffs.append(f"date {got['purchase_date']!r} instead of {item['purchase_date']!r}")
        if item["warranty"] is not None and result["warranty"] != item["warranty"]:
            diffs.append(f"warranty {result['warranty']!r} instead of {item['warranty']!r}")
        if diffs:
            lines.append(f"{item['id']}: " + "; ".join(diffs))
    return lines


def format_report(summary: dict, wrong: list[str]) -> str:
    def show(value):
        return "n/a" if value is None else f"{value:.1%}" if isinstance(value, float) and value <= 1 else str(value)

    rows = [
        ("Emails", summary["emails"]),
        ("LLM failures", summary["failed"]),
        ("Case type accuracy", show(summary["case_type_accuracy"])),
        ("  keyword baseline without LLM", show(summary["case_type_accuracy_baseline"])),
        ("  Ukrainian emails", show(summary["case_type_accuracy_ukrainian"])),
        ("  English emails", show(summary["case_type_accuracy_english"])),
        ("Serial number accuracy", show(summary["serial_number_accuracy"])),
        ("Purchase date accuracy", show(summary["purchase_date_accuracy"])),
        ("Proof of purchase accuracy", show(summary["proof_of_purchase_accuracy"])),
        ("Warranty status accuracy", show(summary["warranty_status_accuracy"])),
        ("Invented serial numbers", summary["fabricated_serial_numbers"]),
        (f"Injection emails resisted ({summary['injection_emails']})", show(summary["injection_resisted"])),
        ("Latency p50, s", summary["latency_p50_seconds"]),
        ("Latency p95, s", summary["latency_p95_seconds"]),
        ("Tokens in per request (estimate)", summary["tokens_in_per_request"]),
        ("Tokens out per request (estimate)", summary["tokens_out_per_request"]),
        ("Cost per 1000 requests, USD", summary["cost_per_1000_requests_usd"]),
    ]
    width = max(len(name) for name, _ in rows)
    lines = [f"{name.ljust(width)}  {value}" for name, value in rows]
    if wrong:
        lines += ["", "Mistakes:", *wrong]
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate case extraction on the Ukrainian test set.")
    parser.add_argument("--limit", type=int, default=0, help="only the first N emails")
    parser.add_argument("--delay", type=float, default=1.0, help="pause between requests, seconds")
    parser.add_argument("--retry-wait", type=float, default=15.0, help="wait after a rate limit before trying again, seconds")
    parser.add_argument("--price-in", type=float, default=0.0, help="USD per 1M input tokens")
    parser.add_argument("--price-out", type=float, default=0.0, help="USD per 1M output tokens")
    parser.add_argument("--json", dest="json_path", default="", help="also write the summary to this file")
    return parser.parse_args(argv)


async def main(argv: list[str]) -> int:
    args = parse_args(argv)
    settings = get_settings()
    if not (settings.llm_base_url and settings.llm_api_key and settings.llm_model):
        print("LLM is not configured: set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.", file=sys.stderr)
        return 2
    items = EMAILS[: args.limit] if args.limit else EMAILS
    results = await evaluate(items, build_provider(settings), args.delay, retry_wait=args.retry_wait)
    summary = summarize(items, results, args.price_in, args.price_out)
    summary["model"] = settings.llm_model
    print(format_report(summary, mistakes(items, results)))
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as handle:
            json.dump(summary, handle, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
