import uuid
from datetime import date, datetime, timezone
from email.utils import parseaddr
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.provider import LLMError, LLMNotConfiguredError, LLMProvider, LLMRateLimitError, LLMUnavailableError
from app.models import CaseEmail, ConnectedAccount, Email, RmaCase, WarrantyRule
from app.services.case_extraction import CASE_CREATING_TYPES, CaseExtraction, extract_case_data
from app.services.sales import reconcile
from app.services.warranty import WarrantyResult, check_warranty, missing_info

CaseStatus = Literal[
    "New", "Waiting for Information", "Under Review", "Approved", "Rejected", "In Repair", "Resolved", "Closed"
]
STATUSES = (
    "New",
    "Waiting for Information",
    "Under Review",
    "Approved",
    "Rejected",
    "In Repair",
    "Resolved",
    "Closed",
)
TEXT_FIELDS = (
    "customer_name",
    "customer_email",
    "product_name",
    "product_model",
    "serial_number",
    "purchase_date",
    "issue_description",
    "desired_resolution",
)


async def next_number(db: AsyncSession, user_id: uuid.UUID) -> int:
    highest = await db.scalar(select(func.max(RmaCase.number)).where(RmaCase.user_id == user_id))
    return (highest or 0) + 1


async def case_for_thread(db: AsyncSession, email: Email) -> RmaCase | None:
    if not email.thread_id:
        return None
    query = (
        select(RmaCase)
        .join(CaseEmail, CaseEmail.case_id == RmaCase.id)
        .join(Email, Email.id == CaseEmail.email_id)
        .where(Email.user_id == email.user_id, RmaCase.user_id == email.user_id, Email.thread_id == email.thread_id)
        .order_by(RmaCase.number)
        .limit(1)
    )
    return await db.scalar(query)


async def case_for_product(db: AsyncSession, user_id: uuid.UUID, data: CaseExtraction) -> RmaCase | None:
    if not data.serial_number or not data.customer_email:
        return None
    query = (
        select(RmaCase)
        .where(
            RmaCase.user_id == user_id,
            func.lower(RmaCase.serial_number) == data.serial_number.lower(),
            func.lower(RmaCase.customer_email) == data.customer_email.lower(),
        )
        .order_by(RmaCase.number)
        .limit(1)
    )
    return await db.scalar(query)


def _merge(case: RmaCase, data: CaseExtraction) -> None:
    for name in TEXT_FIELDS:
        value = getattr(data, name)
        if value is not None and getattr(case, name) is None:
            setattr(case, name, value)
    case.proof_of_purchase = case.proof_of_purchase or data.has_proof_of_purchase


async def apply_warranty(db: AsyncSession, case: RmaCase, today: date) -> None:
    rules = list((await db.execute(select(WarrantyRule).where(WarrantyRule.user_id == case.user_id))).scalars())
    registry = await reconcile(db, case)
    if registry.conflict:
        result = WarrantyResult("Requires Manual Review", [registry.conflict], missing_info(case))
    else:
        result = check_warranty(case, rules, today)
        result.reasons = [*result.reasons, *registry.notes]
    case.warranty_status = result.status
    case.warranty_reasons = result.reasons
    case.missing_info = result.missing


async def _is_own_message(db: AsyncSession, email: Email) -> bool:
    address = await db.scalar(select(ConnectedAccount.email_address).where(ConnectedAccount.id == email.connected_account_id))
    return address is not None and parseaddr(email.sender)[1].lower() == address.lower()


async def _link(db: AsyncSession, case: RmaCase, email: Email) -> None:
    existing = await db.scalar(select(CaseEmail).where(CaseEmail.email_id == email.id))
    if existing is None:
        db.add(CaseEmail(case_id=case.id, email_id=email.id))


async def process_email(db: AsyncSession, email: Email, llm: LLMProvider, today: date | None = None) -> RmaCase | None:
    today = today or datetime.now(timezone.utc).date()
    thread_case = await case_for_thread(db, email)
    if await _is_own_message(db, email):
        if thread_case is not None:
            await _link(db, thread_case, email)
        email.case_checked_at = datetime.now(timezone.utc)
        await db.commit()
        return thread_case

    data = await extract_case_data(email, llm)
    case = thread_case or await case_for_product(db, email.user_id, data)
    if case is None and data.case_type in CASE_CREATING_TYPES:
        case = RmaCase(
            user_id=email.user_id,
            number=await next_number(db, email.user_id),
            case_type=data.case_type,
            status="New",
        )
        db.add(case)
    if case is not None:
        _merge(case, data)
        if case.status == "Waiting for Information":
            case.status = "Under Review"
        await db.flush()
        await _link(db, case, email)
        await apply_warranty(db, case, today)
    email.case_checked_at = datetime.now(timezone.utc)
    await db.commit()
    if case is not None:
        await db.refresh(case)
    return case


def _unchecked(user_id: uuid.UUID):
    return select(Email).where(Email.user_id == user_id, Email.is_spam.is_(False), Email.case_checked_at.is_(None))


async def scan_emails(db: AsyncSession, user_id: uuid.UUID, llm: LLMProvider, limit: int) -> dict:
    query = _unchecked(user_id).order_by(Email.received_at, Email.id).limit(limit)
    emails = list((await db.execute(query)).scalars())
    scanned = created = failed = 0
    stopped = False
    for email in emails:
        before = await db.scalar(select(func.count()).select_from(RmaCase).where(RmaCase.user_id == user_id))
        try:
            await process_email(db, email, llm)
        except LLMRateLimitError:
            stopped = True
            break
        except (LLMNotConfiguredError, LLMUnavailableError):
            raise
        except LLMError:
            failed += 1
            continue
        scanned += 1
        after = await db.scalar(select(func.count()).select_from(RmaCase).where(RmaCase.user_id == user_id))
        created += after - before
    remaining = await db.scalar(select(func.count()).select_from(_unchecked(user_id).subquery()))
    return {"scanned": scanned, "cases_created": created, "failed": failed, "remaining": remaining, "stopped_by_limit": stopped}


MISSING_LABELS = {
    "serial_number": "serial number",
    "purchase_date": "purchase date",
    "proof_of_purchase": "proof of purchase",
    "product_model": "product model",
    "issue_description": "description of the problem",
}
HISTORY_LIMIT = 5
HISTORY_CHARS = 600


async def case_context(db: AsyncSession, email: Email) -> str | None:
    case = await db.scalar(
        select(RmaCase)
        .join(CaseEmail, CaseEmail.case_id == RmaCase.id)
        .where(CaseEmail.email_id == email.id, RmaCase.user_id == email.user_id)
    )
    if case is None:
        return None
    fields = [
        ("Case", f"#{case.number}"),
        ("Type", case.case_type),
        ("Case status", case.status),
        ("Customer", case.customer_name),
        ("Product", " ".join(part for part in (case.product_name, case.product_model) if part) or None),
        ("Serial number", case.serial_number),
        ("Purchase date", case.purchase_date.isoformat() if case.purchase_date else None),
        ("Proof of purchase provided", "yes" if case.proof_of_purchase else "no"),
        ("Problem", case.issue_description),
        ("Customer wants", case.desired_resolution),
        ("Preliminary warranty check", case.warranty_status),
    ]
    lines = [f"{name}: {value}" for name, value in fields if value]
    lines += [f"Warranty note: {reason}" for reason in case.warranty_reasons or []]
    missing = [MISSING_LABELS.get(key, key) for key in case.missing_info or []]
    lines.append("Missing information: " + (", ".join(missing) if missing else "none"))
    earlier = await db.execute(
        select(Email)
        .join(CaseEmail, CaseEmail.email_id == Email.id)
        .where(CaseEmail.case_id == case.id, Email.id != email.id, Email.received_at < email.received_at)
        .order_by(Email.received_at.desc())
        .limit(HISTORY_LIMIT)
    )
    history = list(earlier.scalars())[::-1]
    if history:
        lines.append("Earlier correspondence:")
        for item in history:
            text = (item.body or item.snippet or "")[:HISTORY_CHARS]
            lines.append(f"- {item.received_at:%Y-%m-%d} from {item.sender}: {text}")
    return "\n".join(lines)
