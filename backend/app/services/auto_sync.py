import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMProvider
from app.models import ConnectedAccount
from app.services import gmail as gmail_service
from app.services.cases import scan_emails
from app.services.email_sync import sync_emails
from app.services.gmail_provider import GmailProvider
from app.services.mail_provider import MailProvider, MailProviderError

logger = logging.getLogger(__name__)

SyncSchedule = Literal["off", "hourly", "every_3h", "every_6h", "twice_daily"]
INTERVALS = {"hourly": timedelta(hours=1), "every_3h": timedelta(hours=3), "every_6h": timedelta(hours=6)}
DAILY_SLOTS = (time(8), time(18))
EARLY_MARGIN = timedelta(minutes=5)
SCAN_LIMIT = 10
SYNC_ERROR = "Gmail refused the request. Reconnect the account or sync manually."

ProviderFactory = Callable[[AsyncSession, ConnectedAccount], Awaitable[MailProvider]]


async def gmail_provider(db: AsyncSession, account: ConnectedAccount) -> MailProvider:
    return GmailProvider(await gmail_service.get_valid_access_token(db, account))


def latest_slot(now: datetime, zone: ZoneInfo) -> datetime:
    local = now.astimezone(zone)
    slots = [
        datetime.combine(local.date() + timedelta(days=offset), at, tzinfo=zone)
        for offset in (-1, 0)
        for at in DAILY_SLOTS
    ]
    return max(slot for slot in slots if slot <= local)


def is_due(account: ConnectedAccount, now: datetime, zone: ZoneInfo) -> bool:
    if account.sync_schedule == "off" or account.sync_error:
        return False
    last = account.last_synced_at
    if last is None:
        return True
    if account.sync_schedule == "twice_daily":
        return last < latest_slot(now, zone)
    return now - last >= INTERVALS[account.sync_schedule] - EARLY_MARGIN


async def sync_account(
    session_maker: async_sessionmaker[AsyncSession],
    account_id,
    provider_for: ProviderFactory,
    llm: LLMProvider | None,
) -> None:
    async with session_maker() as db:
        account = await db.get(ConnectedAccount, account_id)
        if account is None:
            return
        try:
            await sync_emails(db, account, await provider_for(db, account))
        except (gmail_service.GmailOAuthError, MailProviderError):
            await db.rollback()
            account.sync_error = SYNC_ERROR
            await db.commit()
            logger.warning("Automatic sync paused for account %s", account.id)
            return
        if account.auto_scan and llm is not None:
            try:
                await scan_emails(db, account.user_id, llm, SCAN_LIMIT)
            except LLMError:
                logger.warning("Automatic scan skipped for account %s", account.id)


async def run_due(
    session_maker: async_sessionmaker[AsyncSession] = SessionLocal,
    now: datetime | None = None,
    zone: ZoneInfo | None = None,
    provider_for: ProviderFactory = gmail_provider,
    llm: LLMProvider | None = None,
) -> int:
    settings = get_settings()
    zone = zone or ZoneInfo(settings.auto_sync_timezone)
    now = now or datetime.now(timezone.utc)
    async with session_maker() as db:
        accounts = (
            await db.execute(
                select(ConnectedAccount).where(
                    ConnectedAccount.sync_schedule != "off", ConnectedAccount.sync_error.is_(None)
                )
            )
        ).scalars()
        due = [account.id for account in accounts if is_due(account, now, zone)]
    if due and llm is None:
        llm = get_llm_provider()
    for account_id in due:
        try:
            await sync_account(session_maker, account_id, provider_for, llm)
        except Exception:
            logger.exception("Automatic sync failed for account %s", account_id)
    return len(due)


async def auto_sync_loop() -> None:
    tick = get_settings().auto_sync_tick_seconds
    while True:
        try:
            await run_due()
        except Exception:
            logger.exception("Automatic sync run failed")
        await asyncio.sleep(tick)
