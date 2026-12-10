from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.api.routes import emails as emails_route
from app.core.encryption import encrypt_token
from app.models import ConnectedAccount, Email
from app.services.email_sync import sync_emails
from app.services.mail_provider import MailProviderError, MessageMeta

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me User"}
OTHER = {"email": "other@example.com", "password": "LongEnough123", "full_name": "Other User"}
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class FakeProvider:
    def __init__(self, count=0, fail=False):
        self.fail = fail
        self.list_calls = []
        self.meta_calls = []
        self.messages = [
            MessageMeta(f"m{i}", f"t{i}", "sender@example.com", f"Subject {i}", f"snippet {i}", NOW - timedelta(minutes=i), False, True)
            for i in range(count)
        ]

    async def list_message_ids(self, limit, page_token=None):
        if self.fail:
            raise MailProviderError("down")
        self.list_calls.append((limit, page_token))
        start = int(page_token or 0)
        page = self.messages[start : start + limit]
        next_token = str(start + limit) if start + limit < len(self.messages) else None
        return [message.provider_message_id for message in page], next_token

    async def get_message_meta(self, message_id):
        self.meta_calls.append(message_id)
        return next(message for message in self.messages if message.provider_message_id == message_id)


async def register_and_login(client, user=USER):
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return UUID(registered["id"]), {"Authorization": f"Bearer {tokens['access_token']}"}


async def add_account(session_maker, user_id, address="gmail@example.com"):
    async with session_maker() as session:
        account = ConnectedAccount(
            user_id=user_id,
            email_address=address,
            encrypted_access_token=encrypt_token("ya29.access"),
            encrypted_refresh_token=encrypt_token("1//refresh"),
            token_expires_at=NOW + timedelta(days=3650),
        )
        session.add(account)
        await session.commit()
        return account


async def add_email(session_maker, account, message_id, **fields):
    values = dict(
        user_id=account.user_id,
        connected_account_id=account.id,
        provider_message_id=message_id,
        sender="sender@example.com",
        subject="Subject",
        snippet="snippet",
        received_at=NOW,
    )
    values.update(fields)
    async with session_maker() as session:
        email = Email(**values)
        session.add(email)
        await session.commit()
        return email


async def count_emails(session_maker):
    async with session_maker() as session:
        return await session.scalar(select(func.count()).select_from(Email))


async def test_sync_follows_pages_and_stores_all_messages(client, session_maker):
    user_id, _ = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    provider = FakeProvider(count=60)

    async with session_maker() as session:
        created = await sync_emails(session, account, provider)

    assert created == 60
    assert await count_emails(session_maker) == 60
    assert [token for _, token in provider.list_calls] == [None, "25", "50"]


async def test_sync_never_fetches_more_than_the_limit(client, session_maker):
    user_id, _ = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    provider = FakeProvider(count=250)

    async with session_maker() as session:
        created = await sync_emails(session, account, provider, max_messages=40)

    assert created == 40
    assert len(provider.meta_calls) == 40


async def test_second_sync_skips_known_messages(client, session_maker):
    user_id, _ = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    provider = FakeProvider(count=30)
    async with session_maker() as session:
        await sync_emails(session, account, provider)
    provider.meta_calls.clear()

    async with session_maker() as session:
        created = await sync_emails(session, account, provider)

    assert created == 0
    assert provider.meta_calls == []
    assert await count_emails(session_maker) == 30


async def test_sync_stores_metadata_for_the_account_owner(client, session_maker):
    user_id, _ = await register_and_login(client)
    account = await add_account(session_maker, user_id)

    async with session_maker() as session:
        await sync_emails(session, account, FakeProvider(count=1))

    async with session_maker() as session:
        email = (await session.execute(select(Email))).scalar_one()
    assert (email.user_id, email.connected_account_id) == (user_id, account.id)
    assert (email.provider_message_id, email.subject, email.is_read, email.has_attachments) == ("m0", "Subject 0", True, False)


async def test_sync_endpoint_requires_authentication(client):
    assert (await client.post("/api/emails/sync")).status_code == 401


async def test_sync_endpoint_imports_emails_of_current_user_only(client, session_maker, monkeypatch):
    user_id, headers = await register_and_login(client)
    other_id, _ = await register_and_login(client, OTHER)
    await add_account(session_maker, user_id)
    await add_account(session_maker, other_id, "other@gmail.com")
    provider = FakeProvider(count=3)

    async def fake_get_provider(db, account):
        return provider

    monkeypatch.setattr(emails_route, "get_provider", fake_get_provider)

    response = await client.post("/api/emails/sync", headers=headers)

    assert response.json() == {"created": 3}
    async with session_maker() as session:
        owners = set((await session.execute(select(Email.user_id))).scalars())
    assert owners == {user_id}


async def test_sync_endpoint_returns_502_when_provider_fails(client, session_maker, monkeypatch):
    user_id, headers = await register_and_login(client)
    await add_account(session_maker, user_id)

    async def fake_get_provider(db, account):
        return FakeProvider(fail=True)

    monkeypatch.setattr(emails_route, "get_provider", fake_get_provider)

    assert (await client.post("/api/emails/sync", headers=headers)).status_code == 502


async def test_sync_endpoint_without_accounts_creates_nothing(client):
    _, headers = await register_and_login(client)

    assert (await client.post("/api/emails/sync", headers=headers)).json() == {"created": 0}


async def test_list_requires_authentication(client):
    assert (await client.get("/api/emails")).status_code == 401


async def test_list_is_paginated_newest_first(client, session_maker):
    user_id, headers = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    for index in range(5):
        await add_email(session_maker, account, f"m{index}", subject=f"S{index}", received_at=NOW + timedelta(hours=index))

    page = (await client.get("/api/emails", params={"limit": 2, "offset": 1}, headers=headers)).json()

    assert page["total"] == 5
    assert (page["limit"], page["offset"]) == (2, 1)
    assert [item["subject"] for item in page["items"]] == ["S3", "S2"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
async def test_list_rejects_invalid_pagination(client, params):
    _, headers = await register_and_login(client)

    assert (await client.get("/api/emails", params=params, headers=headers)).status_code == 422


async def test_list_filters_by_read_state_and_attachments(client, session_maker):
    user_id, headers = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "a", subject="unread", is_read=False)
    await add_email(session_maker, account, "b", subject="read", is_read=True)
    await add_email(session_maker, account, "c", subject="file", has_attachments=True)

    unread = (await client.get("/api/emails", params={"is_read": False}, headers=headers)).json()
    attached = (await client.get("/api/emails", params={"has_attachments": True}, headers=headers)).json()

    assert sorted(item["subject"] for item in unread["items"]) == ["file", "unread"]
    assert [item["subject"] for item in attached["items"]] == ["file"]


async def test_list_filters_by_account(client, session_maker):
    user_id, headers = await register_and_login(client)
    first = await add_account(session_maker, user_id, "one@gmail.com")
    second = await add_account(session_maker, user_id, "two@gmail.com")
    await add_email(session_maker, first, "a", subject="from first")
    await add_email(session_maker, second, "b", subject="from second")

    page = (await client.get("/api/emails", params={"account_id": str(second.id)}, headers=headers)).json()

    assert [item["subject"] for item in page["items"]] == ["from second"]


async def test_search_matches_subject_sender_and_snippet_case_insensitively(client, session_maker):
    user_id, headers = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "a", subject="Invoice March")
    await add_email(session_maker, account, "b", subject="x", sender="Billing <billing@shop.com>")
    await add_email(session_maker, account, "c", subject="y", snippet="your INVOICE is ready")
    await add_email(session_maker, account, "d", subject="unrelated")

    page = (await client.get("/api/emails", params={"q": "invoice"}, headers=headers)).json()
    by_sender = (await client.get("/api/emails", params={"q": "billing@"}, headers=headers)).json()

    assert page["total"] == 2
    assert by_sender["total"] == 1


async def test_search_treats_wildcards_literally(client, session_maker):
    user_id, headers = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "a", subject="100% done")
    await add_email(session_maker, account, "b", subject="plain")

    page = (await client.get("/api/emails", params={"q": "%"}, headers=headers)).json()

    assert [item["subject"] for item in page["items"]] == ["100% done"]


async def test_list_and_detail_are_isolated_between_users(client, session_maker):
    user_id, headers = await register_and_login(client)
    other_id, other_headers = await register_and_login(client, OTHER)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "a", subject="private")

    theirs = (await client.get("/api/emails", headers=other_headers)).json()
    foreign = await client.get(f"/api/emails/{email.id}", headers=other_headers)

    assert theirs["total"] == 0
    assert foreign.status_code == 404


async def test_detail_returns_own_email_and_404_for_unknown(client, session_maker):
    user_id, headers = await register_and_login(client)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "a", subject="hello")

    found = await client.get(f"/api/emails/{email.id}", headers=headers)
    missing = await client.get(f"/api/emails/{uuid4()}", headers=headers)

    assert found.json()["subject"] == "hello"
    assert missing.status_code == 404
