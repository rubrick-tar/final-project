from datetime import datetime, timedelta, timezone

from tests.helpers import OTHER, login
from tests.test_emails import add_account, add_email

NOW = datetime.now(timezone.utc)


async def test_email_stats_count_inbox_and_spam(client, session_maker):
    user_id, headers = await login(client)
    account = await add_account(session_maker, user_id)
    await add_email(session_maker, account, "m1", received_at=NOW - timedelta(days=1))
    await add_email(session_maker, account, "m2", received_at=NOW - timedelta(days=60), is_read=True)
    await add_email(session_maker, account, "m3", is_spam=True)

    stats = (await client.get("/api/analytics/emails", headers=headers)).json()

    assert stats["total"] == 2
    assert stats["unread"] == 1
    assert stats["spam"] == 1
    assert stats["last_30_days"] == 1


async def test_email_stats_exclude_spam_and_other_users(client, session_maker):
    user_id, headers = await login(client)
    other_id, _ = await login(client, OTHER)
    account = await add_account(session_maker, user_id)
    other_account = await add_account(session_maker, other_id, "other@gmail.com")
    await add_email(session_maker, account, "m1", is_spam=True)
    await add_email(session_maker, other_account, "m2")

    stats = (await client.get("/api/analytics/emails", headers=headers)).json()

    assert stats["total"] == 0 and stats["spam"] == 1


async def test_analytics_require_auth(client):
    assert (await client.get("/api/analytics/emails")).status_code == 401
