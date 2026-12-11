from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.encryption import encrypt_token
from app.models import ConnectedAccount, Email, EmailCategory, FollowUp
from app.services.followups import REASON_ASKS, REASON_OVERDUE, list_followups, refresh_followups, resolve_followup

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me"}
OTHER = {"email": "other@example.com", "password": "LongEnough123", "full_name": "Other"}
NOW = datetime(2026, 3, 10, 12, tzinfo=timezone.utc)
ASK = "Could you send the report?"


async def login(client, user=USER):
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return UUID(registered["id"]), {"Authorization": f"Bearer {tokens['access_token']}"}


async def add_account(session_maker, user_id, address="me@gmail.com"):
    async with session_maker() as session:
        account = ConnectedAccount(user_id=user_id, email_address=address, encrypted_access_token=encrypt_token("a"))
        session.add(account)
        await session.commit()
        return account


async def add_email(session_maker, account, key, *, days_ago=1, sender="boss@example.com", snippet=ASK, thread="t1", category=None, now=NOW):
    async with session_maker() as session:
        email = Email(
            user_id=account.user_id,
            connected_account_id=account.id,
            provider_message_id=key,
            thread_id=thread,
            sender=sender,
            subject="Report",
            snippet=snippet,
            received_at=now - timedelta(days=days_ago),
        )
        session.add(email)
        await session.flush()
        if category:
            session.add(EmailCategory(user_id=account.user_id, email_id=email.id, category=category, priority="Low"))
        await session.commit()
        return email.id


async def pending(session_maker, user_id, now=NOW):
    async with session_maker() as session:
        await refresh_followups(session, user_id, now)
        return {email.id: item.reason for item, email in await list_followups(session, user_id)}


async def test_request_without_reply_becomes_followup_and_ages(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    fresh = await add_email(session_maker, account, "m1", days_ago=1, thread="t1")
    old = await add_email(session_maker, account, "m2", days_ago=5, thread="t2")

    assert await pending(session_maker, user_id) == {fresh: REASON_ASKS, old: REASON_OVERDUE}
    assert (await pending(session_maker, user_id, NOW + timedelta(days=3)))[fresh] == REASON_OVERDUE


async def test_skips_emails_without_request_marketing_and_own_messages(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "m1", snippet="FYI, the report is attached.", thread="t1")
    await add_email(session_maker, account, "m2", category="Newsletter", thread="t2")
    await add_email(session_maker, account, "m3", sender="Me <ME@gmail.com>", thread="t3")
    await add_email(session_maker, account, "m4", days_ago=40, thread="t4")

    assert await pending(session_maker, user_id) == {}


async def test_ukrainian_request_is_detected(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    email_id = await add_email(session_maker, account, "m1", snippet="Дайте знати, будь ласка, до п'ятниці.")
    assert await pending(session_maker, user_id) == {email_id: REASON_ASKS}


async def test_reply_in_thread_resolves_followup(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    email_id = await add_email(session_maker, account, "m1", days_ago=2)
    assert email_id in await pending(session_maker, user_id)

    await add_email(session_maker, account, "m2", days_ago=1, sender="me@gmail.com", snippet="Sure")

    assert await pending(session_maker, user_id) == {}
    async with session_maker() as session:
        item = await session.scalar(select(FollowUp))
    assert item.is_resolved and item.resolved_at == NOW


async def test_older_own_message_does_not_count_as_reply(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "m1", days_ago=3, sender="me@gmail.com", snippet="Hi")
    email_id = await add_email(session_maker, account, "m2", days_ago=1)
    assert await pending(session_maker, user_id) == {email_id: REASON_ASKS}


async def test_manually_resolved_followup_stays_resolved(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "m1")
    await pending(session_maker, user_id)
    async with session_maker() as session:
        [(item, _)] = await list_followups(session, user_id)
        assert await resolve_followup(session, user_id, item.id, NOW)

    assert await pending(session_maker, user_id) == {}


async def test_endpoint_lists_and_resolves_own_followups_only(client, session_maker):
    user_id, headers = await login(client)
    other_id, other_headers = await login(client, OTHER)
    today = datetime.now(timezone.utc)
    email_id = await add_email(session_maker, await add_account(session_maker, user_id), "m1", now=today)
    await add_email(session_maker, await add_account(session_maker, other_id, "other@gmail.com"), "m1", now=today)

    response = await client.get("/api/follow-ups", headers=headers)
    assert response.status_code == 200
    [item] = response.json()
    assert (item["email_id"], item["sender"], item["subject"], item["reason"]) == (str(email_id), "boss@example.com", "Report", REASON_ASKS)

    assert (await client.post(f"/api/follow-ups/{item['id']}/resolve", headers=other_headers)).status_code == 404
    assert (await client.post(f"/api/follow-ups/{item['id']}/resolve", headers=headers)).status_code == 204
    assert (await client.get("/api/follow-ups", headers=headers)).json() == []
    assert len((await client.get("/api/follow-ups", headers=other_headers)).json()) == 1


async def test_followups_require_auth(client):
    assert (await client.get("/api/follow-ups")).status_code == 401
    assert (await client.post(f"/api/follow-ups/{uuid4()}/resolve")).status_code == 401


async def test_spam_never_becomes_followup(client, session_maker):
    user_id, _ = await login(client)
    account = await add_account(session_maker, user_id)
    junk = await add_email(session_maker, account, "m1", thread="t1")
    normal = await add_email(session_maker, account, "m2", thread="t2")
    async with session_maker() as session:
        (await session.get(Email, junk)).is_spam = True
        await session.commit()

    assert set(await pending(session_maker, user_id)) == {normal}
