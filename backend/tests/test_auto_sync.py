import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select, update

from app.llm.provider import LLMUnavailableError
from app.models import ConnectedAccount, Email, RmaCase
from app.services.auto_sync import is_due, latest_slot, run_due
from app.services.gmail import GmailOAuthError
from tests.helpers import FakeLLM
from tests.test_emails import FakeProvider, add_account, register_and_login

KYIV = ZoneInfo("Europe/Kyiv")
NOW = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)


def account(schedule="hourly", last=None, error=None):
    return ConnectedAccount(sync_schedule=schedule, last_synced_at=last, sync_error=error)


@pytest.mark.parametrize(
    ("schedule", "last", "error", "due"),
    [
        ("off", None, None, False),
        ("hourly", None, None, True),
        ("hourly", NOW - timedelta(minutes=50), None, False),
        ("hourly", NOW - timedelta(minutes=56), None, True),
        ("every_3h", NOW - timedelta(hours=2), None, False),
        ("every_3h", NOW - timedelta(hours=3), None, True),
        ("every_6h", NOW - timedelta(hours=5), None, False),
        ("every_6h", NOW - timedelta(hours=6), None, True),
        ("hourly", NOW - timedelta(days=2), "Gmail refused the request.", False),
    ],
)
def test_interval_schedules(schedule, last, error, due):
    assert is_due(account(schedule, last, error), NOW, KYIV) is due


@pytest.mark.parametrize(
    ("now_utc", "last_utc", "due"),
    [
        ((5, 30), (4, 0), True),
        ((5, 30), (5, 10), False),
        ((14, 59), (5, 10), False),
        ((15, 1), (5, 10), True),
        ((15, 1), (15, 0), False),
    ],
)
def test_twice_a_day_runs_at_eight_and_six_local_time(now_utc, last_utc, due):
    now = datetime(2026, 7, 1, *now_utc, tzinfo=timezone.utc)
    last = datetime(2026, 7, 1, *last_utc, tzinfo=timezone.utc)

    assert is_due(account("twice_daily", last), now, KYIV) is due


def test_latest_slot_falls_back_to_the_evening_of_the_day_before():
    early = datetime(2026, 7, 1, 3, 0, tzinfo=timezone.utc)

    assert latest_slot(early, KYIV) == datetime(2026, 6, 30, 18, 0, tzinfo=KYIV)


async def configure(session_maker, account_id, **values):
    async with session_maker() as db:
        await db.execute(update(ConnectedAccount).where(ConnectedAccount.id == account_id).values(**values))
        await db.commit()


async def load(session_maker, account_id):
    async with session_maker() as db:
        return await db.get(ConnectedAccount, account_id)


def factory(providers):
    async def provider_for(db, account):
        provider = providers[account.email_address]
        if isinstance(provider, Exception):
            raise provider
        return provider

    return provider_for


async def emails_of(session_maker):
    async with session_maker() as db:
        return list((await db.execute(select(Email))).scalars())


async def test_due_account_is_synced_and_marked(client, session_maker):
    user_id, _ = await register_and_login(client)
    due = await add_account(session_maker, user_id, "due@example.com")
    off = await add_account(session_maker, user_id, "off@example.com")
    fresh = await add_account(session_maker, user_id, "fresh@example.com")
    await configure(session_maker, due.id, sync_schedule="hourly")
    await configure(session_maker, fresh.id, sync_schedule="hourly", last_synced_at=datetime.now(timezone.utc))
    providers = {"due@example.com": FakeProvider(count=3), "off@example.com": FakeProvider(count=2), "fresh@example.com": FakeProvider(count=2)}

    ran = await run_due(session_maker, zone=KYIV, provider_for=factory(providers), llm=FakeLLM())

    assert ran == 1
    assert len(await emails_of(session_maker)) == 3
    assert (await load(session_maker, due.id)).last_synced_at is not None
    assert (await load(session_maker, off.id)).last_synced_at is None
    assert providers["off@example.com"].list_calls == [] and providers["fresh@example.com"].list_calls == []
    assert await run_due(session_maker, zone=KYIV, provider_for=factory(providers), llm=FakeLLM()) == 0


async def test_failed_sync_pauses_the_account_until_it_is_changed(client, session_maker):
    user_id, _ = await register_and_login(client)
    broken = await add_account(session_maker, user_id, "broken@example.com")
    await configure(session_maker, broken.id, sync_schedule="hourly")

    await run_due(session_maker, zone=KYIV, provider_for=factory({"broken@example.com": GmailOAuthError("revoked")}), llm=FakeLLM())

    assert (await load(session_maker, broken.id)).sync_error
    healthy = {"broken@example.com": FakeProvider(count=1)}
    assert await run_due(session_maker, zone=KYIV, provider_for=factory(healthy), llm=FakeLLM()) == 0
    assert healthy["broken@example.com"].list_calls == []


async def test_provider_error_pauses_the_account(client, session_maker):
    user_id, _ = await register_and_login(client)
    down = await add_account(session_maker, user_id, "down@example.com")
    await configure(session_maker, down.id, sync_schedule="hourly")

    await run_due(session_maker, zone=KYIV, provider_for=factory({"down@example.com": FakeProvider(fail=True)}), llm=FakeLLM())

    assert (await load(session_maker, down.id)).sync_error


async def test_an_unexpected_error_does_not_stop_the_other_accounts(client, session_maker):
    user_id, _ = await register_and_login(client)
    first = await add_account(session_maker, user_id, "first@example.com")
    second = await add_account(session_maker, user_id, "second@example.com")
    await configure(session_maker, first.id, sync_schedule="hourly")
    await configure(session_maker, second.id, sync_schedule="hourly")
    providers = {"first@example.com": RuntimeError("boom"), "second@example.com": FakeProvider(count=2)}

    await run_due(session_maker, zone=KYIV, provider_for=factory(providers), llm=FakeLLM())

    assert len(await emails_of(session_maker)) == 2
    assert (await load(session_maker, first.id)).sync_error is None


CASE_JSON = json.dumps({"case_type": "Warranty Claim", "product_name": "printer"})


async def test_auto_scan_runs_only_when_it_is_on(client, session_maker):
    user_id, _ = await register_and_login(client)
    scanning = await add_account(session_maker, user_id, "scan@example.com")
    plain = await add_account(session_maker, user_id, "plain@example.com")
    await configure(session_maker, scanning.id, sync_schedule="hourly", auto_scan=True)
    await configure(session_maker, plain.id, sync_schedule="hourly")
    llm = FakeLLM(reply=CASE_JSON)
    providers = {"scan@example.com": FakeProvider(count=2), "plain@example.com": FakeProvider(count=0)}

    await run_due(session_maker, zone=KYIV, provider_for=factory(providers), llm=llm)

    assert llm.calls == 2
    async with session_maker() as db:
        assert len((await db.execute(select(RmaCase))).scalars().all()) == 2


async def test_scan_without_auto_scan_never_calls_the_model(client, session_maker):
    user_id, _ = await register_and_login(client)
    plain = await add_account(session_maker, user_id, "plain@example.com")
    await configure(session_maker, plain.id, sync_schedule="hourly")
    llm = FakeLLM(reply=CASE_JSON)

    await run_due(session_maker, zone=KYIV, provider_for=factory({"plain@example.com": FakeProvider(count=2)}), llm=llm)

    assert llm.calls == 0 and len(await emails_of(session_maker)) == 2


async def test_an_unavailable_model_does_not_pause_the_sync(client, session_maker):
    user_id, _ = await register_and_login(client)
    scanning = await add_account(session_maker, user_id, "scan@example.com")
    await configure(session_maker, scanning.id, sync_schedule="hourly", auto_scan=True)

    await run_due(
        session_maker,
        zone=KYIV,
        provider_for=factory({"scan@example.com": FakeProvider(count=1)}),
        llm=FakeLLM(error=LLMUnavailableError("down")),
    )

    saved = await load(session_maker, scanning.id)
    assert saved.sync_error is None and saved.last_synced_at is not None
