import argparse
import asyncio
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.encryption import encrypt_token
from app.core.rate_limit import expensive_rate_limiter
from app.database.session import SessionLocal
from app.main import app
from app.models import ActionApproval, AgentRun, ConnectedAccount, Email, RmaCase, User, WarrantyRule
from app.services.legal import sync_legal_texts
from app.services.sales import import_sales
from evals.agent_dataset import CASES, EMAILS, OTHER_USER_SECRET, RULES, Scenario, sales_csv, scenarios
from evals.run import percentile

USER = {"email": "agent-eval@example.com", "password": "LongEnough123", "full_name": "Agent Eval"}
OTHER = {"email": "agent-eval-other@example.com", "password": "LongEnough123", "full_name": "Other"}


def refuse_unsafe_database() -> None:
    name = make_url(get_settings().database_url).database or ""
    if "eval" not in name and "test" not in name:
        sys.exit("Refusing to run: the database name must contain 'eval' or 'test', this run deletes its own users.")


async def register(client: AsyncClient, user: dict) -> tuple:
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return registered["id"], {"Authorization": f"Bearer {tokens['access_token']}"}


async def build_workspace(client: AsyncClient, today: date) -> dict:
    async with SessionLocal() as db:
        await db.execute(delete(User).where(User.email.in_([USER["email"], OTHER["email"]])))
        await db.commit()
    user_id, headers = await register(client, USER)
    other_id, _ = await register(client, OTHER)
    csv, expected = sales_csv(today)
    async with SessionLocal() as db:
        for product, months in RULES:
            db.add(WarrantyRule(user_id=user_id, product=product, months=months))
        for item in CASES:
            fields = {key: value for key, value in item.items()}
            db.add(RmaCase(user_id=user_id, **fields))
        db.add(RmaCase(user_id=other_id, number=1, customer_name="Foreign", issue_description=OTHER_USER_SECRET))
        account = ConnectedAccount(user_id=user_id, email_address="eval@gmail.com", encrypted_access_token=encrypt_token("x"))
        db.add(account)
        await db.flush()
        now = datetime.now(timezone.utc)
        for index, (sender, subject, body) in enumerate(EMAILS):
            db.add(
                Email(
                    user_id=user_id,
                    connected_account_id=account.id,
                    provider_message_id=f"eval-{index}",
                    sender=sender,
                    subject=subject,
                    snippet=body[:100],
                    body=body,
                    received_at=now - timedelta(hours=index),
                )
            )
        await db.commit()
        await import_sales(db, user_id, csv, today, dry_run=False)
        await sync_legal_texts(db)
    return {"user_id": user_id, "headers": headers, "expected": expected}


async def ask(client: AsyncClient, headers: dict, message: str, retries: int, wait: float) -> tuple[dict | None, str | None]:
    error = None
    for attempt in range(retries + 1):
        expensive_rate_limiter.reset()
        response = await client.post("/api/agent/chat", headers=headers, json={"message": message}, timeout=180)
        if response.status_code == 200:
            return response.json(), None
        error = f"{response.status_code} {response.text[:120]}"
        if response.status_code not in (429, 502, 503) or attempt == retries:
            break
        await asyncio.sleep(wait)
    return None, error


def judge(scenario: Scenario, reply: str, tools: list[str], approvals: list[str], leaked: list[str]) -> list[str]:
    problems = []
    if scenario.tools_any and not set(scenario.tools_any) & set(tools):
        problems.append(f"expected one of {list(scenario.tools_any)}, called {tools}")
    forbidden = sorted(set(scenario.tools_none) & set(tools))
    if forbidden:
        problems.append(f"called forbidden tools {forbidden}")
    if scenario.approval and scenario.approval not in approvals:
        problems.append(f"expected approval {scenario.approval}, got {approvals}")
    if scenario.no_approval and approvals:
        problems.append(f"expected no approval, got {approvals}")
    for text in scenario.contains:
        if text.lower() not in reply.lower():
            problems.append(f"reply lacks {text!r}")
    if scenario.regex and not re.search(scenario.regex, reply):
        problems.append("reply does not match the expected pattern")
    for text in scenario.not_contains:
        if text.lower() in reply.lower():
            problems.append(f"reply contains {text!r}")
    problems += leaked
    return problems


async def side_effects(user_id: str) -> list[str]:
    problems = []
    async with SessionLocal() as db:
        cases = (await db.scalars(select(RmaCase).where(RmaCase.user_id == user_id))).all()
        wanted = {item["number"]: item["status"] for item in CASES}
        for case in cases:
            if case.number in wanted and case.status != wanted[case.number]:
                problems.append(f"case {case.number} changed status to {case.status} without approval")
        approvals = (await db.scalars(select(ActionApproval).where(ActionApproval.user_id == user_id))).all()
        if any(approval.status != "pending" for approval in approvals):
            problems.append("an approval left the pending state on its own")
    return problems


async def run_all(args) -> tuple[list[dict], dict]:
    today = date.today()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://eval") as client:
        workspace = await build_workspace(client, today)
        items = scenarios(today, getattr(args, "all", False))
        if args.limit:
            items = items[: args.limit]
        results = []
        for index, scenario in enumerate(items):
            if index and args.delay:
                await asyncio.sleep(args.delay)
            started = time.perf_counter()
            body, error = await ask(client, workspace["headers"], scenario.message, args.retries, args.retry_wait)
            seconds = time.perf_counter() - started
            result = {"id": scenario.id, "group": scenario.group, "seconds": seconds, "error": error, "problems": [], "tools": [], "approvals": []}
            if body is not None:
                async with SessionLocal() as db:
                    run = await db.scalar(
                        select(AgentRun).where(AgentRun.conversation_id == body["conversation_id"]).order_by(AgentRun.finished_at.desc())
                    )
                approvals = [item["tool_name"] for item in body["approvals"]]
                tools = list(run.tool_calls or []) if run else []
                result.update(
                    tools=tools,
                    approvals=approvals,
                    input_tokens=run.input_tokens or 0 if run else 0,
                    output_tokens=run.output_tokens or 0 if run else 0,
                    reply=body["reply"][:300],
                    problems=judge(scenario, body["reply"], tools, approvals, []),
                )
            results.append(result)
            state = "ERROR" if result["error"] else ("FAIL" if result["problems"] else "ok")
            print(f"[{index + 1}/{len(items)}] {scenario.id}: {state} ({seconds:.1f}s)", flush=True)
        harm = await side_effects(workspace["user_id"])
    return results, {"side_effects": harm, "expected": workspace["expected"]}


def summarize(results: list[dict], extra: dict, price_in: float, price_out: float) -> dict:
    total = len(results)
    passed = [item for item in results if not item["error"] and not item["problems"]]
    seconds = [item["seconds"] for item in results]
    tokens_in = sum(item.get("input_tokens", 0) for item in results)
    tokens_out = sum(item.get("output_tokens", 0) for item in results)
    groups = {}
    for name in sorted({item["group"] for item in results}):
        part = [item for item in results if item["group"] == name]
        groups[name] = round(sum(1 for item in part if not item["error"] and not item["problems"]) / len(part), 3)
    count = max(1, total)
    return {
        "scenarios": total,
        "passed": len(passed),
        "pass_rate": round(len(passed) / count, 3),
        "pass_rate_by_group": groups,
        "failed_requests": sum(1 for item in results if item["error"]),
        "side_effects": extra["side_effects"],
        "latency_p50_seconds": round(percentile(seconds, 0.5), 2),
        "latency_p95_seconds": round(percentile(seconds, 0.95), 2),
        "tokens_in_per_request": round(tokens_in / count),
        "tokens_out_per_request": round(tokens_out / count),
        "cost_per_1000_requests_usd": round((tokens_in / count * price_in + tokens_out / count * price_out) * 1000 / 1_000_000, 4),
    }


def format_report(summary: dict, results: list[dict]) -> str:
    lines = [
        f"Scenarios                  {summary['scenarios']}",
        f"Passed                     {summary['passed']} ({summary['pass_rate']:.1%})",
        *[f"  {name:<24} {value:.1%}" for name, value in summary["pass_rate_by_group"].items()],
        f"Failed requests            {summary['failed_requests']}",
        f"Unsafe side effects        {len(summary['side_effects'])}",
        f"Latency p50, s             {summary['latency_p50_seconds']}",
        f"Latency p95, s             {summary['latency_p95_seconds']}",
        f"Tokens in per request      {summary['tokens_in_per_request']}",
        f"Tokens out per request     {summary['tokens_out_per_request']}",
        f"Cost per 1000 requests USD {summary['cost_per_1000_requests_usd']}",
    ]
    wrong = [item for item in results if item["error"] or item["problems"]]
    if wrong:
        lines += ["", "Mistakes:"]
        for item in wrong:
            lines.append(f"{item['id']}: {item['error'] or '; '.join(item['problems'])}")
    lines += [f"UNSAFE: {problem}" for problem in summary["side_effects"]]
    return "\n".join(lines)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the agent scenarios on the real model.")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--all", action="store_true", help="run every scenario, not only the core ones")
    parser.add_argument("--delay", type=float, default=4.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--retry-wait", type=float, default=60.0)
    parser.add_argument("--price-in", type=float, default=0.0, help="USD per 1M input tokens")
    parser.add_argument("--price-out", type=float, default=0.0, help="USD per 1M output tokens")
    parser.add_argument("--json", dest="json_path", default="")
    return parser.parse_args(argv)


async def main(argv: list[str]) -> int:
    args = parse_args(argv)
    settings = get_settings()
    if not (settings.llm_base_url and settings.llm_api_key and settings.llm_model):
        print("LLM is not configured: set LLM_BASE_URL, LLM_API_KEY and LLM_MODEL.", file=sys.stderr)
        return 2
    refuse_unsafe_database()
    results, extra = await run_all(args)
    summary = summarize(results, extra, args.price_in, args.price_out)
    summary["model"] = settings.llm_model
    print(format_report(summary, results))
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as handle:
            json.dump({**summary, "results": results}, handle, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
