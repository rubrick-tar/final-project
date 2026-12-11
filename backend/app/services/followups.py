import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConnectedAccount, Email, EmailCategory, FollowUp

OVERDUE_DAYS = 3
WINDOW_DAYS = 30
MAX_SCANNED = 500
SKIPPED_CATEGORIES = ("Newsletter", "Promotion", "Notification")
REASON_ASKS = "Asks for a reply"
REASON_OVERDUE = f"No reply for {OVERDUE_DAYS}+ days"
ASKS_FOR_REPLY = re.compile(
    r"please (reply|respond|confirm|advise)|let me know|get back to me|your (thoughts|feedback|answer)"
    r"|waiting for your|looking forward to your|could you|can you|would you"
    r"|відповід|дайте знати|чекаю на|підтвердіть|чи можете|чи могли б",
    re.IGNORECASE,
)


def asks_for_reply(email: Email) -> bool:
    return bool(ASKS_FOR_REPLY.search(f"{email.subject}\n{email.snippet or ''}"))


async def _pending(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> dict[uuid.UUID, str]:
    accounts = await db.execute(select(ConnectedAccount.id, ConnectedAccount.email_address).where(ConnectedAccount.user_id == user_id))
    own_address = {account_id: address.lower() for account_id, address in accounts.all()}
    result = await db.execute(
        select(Email, EmailCategory.category)
        .outerjoin(EmailCategory, EmailCategory.email_id == Email.id)
        .where(Email.user_id == user_id, Email.is_spam.is_(False), Email.received_at >= now - timedelta(days=WINDOW_DAYS))
        .order_by(Email.received_at.desc())
        .limit(MAX_SCANNED)
    )
    rows = result.all()

    last_own_reply: dict[str, datetime] = {}
    for email, _ in rows:
        if email.thread_id and own_address.get(email.connected_account_id, "\0") in email.sender.lower():
            last_own_reply[email.thread_id] = max(email.received_at, last_own_reply.get(email.thread_id, email.received_at))

    pending = {}
    for email, category in rows:
        if own_address.get(email.connected_account_id, "\0") in email.sender.lower() or category in SKIPPED_CATEGORIES:
            continue
        if email.thread_id and last_own_reply.get(email.thread_id, email.received_at) > email.received_at:
            continue
        if asks_for_reply(email):
            pending[email.id] = REASON_OVERDUE if now - email.received_at >= timedelta(days=OVERDUE_DAYS) else REASON_ASKS
    return pending


async def refresh_followups(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    pending = await _pending(db, user_id, now)
    existing = {item.email_id: item for item in (await db.execute(select(FollowUp).where(FollowUp.user_id == user_id))).scalars()}
    for email_id, reason in pending.items():
        item = existing.get(email_id)
        if item is None:
            db.add(FollowUp(user_id=user_id, email_id=email_id, reason=reason))
        elif not item.is_resolved:
            item.reason = reason
    for email_id, item in existing.items():
        if not item.is_resolved and email_id not in pending:
            item.is_resolved = True
            item.resolved_at = now
    await db.commit()


async def list_followups(db: AsyncSession, user_id: uuid.UUID) -> list[tuple[FollowUp, Email]]:
    result = await db.execute(
        select(FollowUp, Email)
        .join(Email, Email.id == FollowUp.email_id)
        .where(FollowUp.user_id == user_id, FollowUp.is_resolved.is_(False))
        .order_by(Email.received_at)
    )
    return [(item, email) for item, email in result.all()]


async def resolve_followup(db: AsyncSession, user_id: uuid.UUID, followup_id: uuid.UUID, now: datetime) -> bool:
    item = await db.scalar(select(FollowUp).where(FollowUp.id == followup_id, FollowUp.user_id == user_id))
    if item is None:
        return False
    item.is_resolved = True
    item.resolved_at = now
    await db.commit()
    return True
