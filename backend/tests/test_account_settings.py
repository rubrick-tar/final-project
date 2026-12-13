import pytest

from tests.test_emails import OTHER, USER, add_account, register_and_login
from tests.test_auto_sync import configure, load


async def test_new_accounts_start_with_automatic_sync_off(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    await add_account(session_maker, user_id)

    [item] = (await client.get("/api/gmail/accounts", headers=headers)).json()

    assert (item["sync_schedule"], item["auto_scan"], item["last_synced_at"], item["sync_error"]) == ("off", False, None, None)


async def test_settings_are_saved_and_listed(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)

    response = await client.patch(
        f"/api/gmail/accounts/{account.id}", json={"sync_schedule": "twice_daily", "auto_scan": True}, headers=headers
    )

    assert response.status_code == 200
    assert (response.json()["sync_schedule"], response.json()["auto_scan"]) == ("twice_daily", True)
    assert (await client.get("/api/gmail/accounts", headers=headers)).json()[0]["sync_schedule"] == "twice_daily"


async def test_saving_settings_resumes_a_paused_account(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await configure(session_maker, account.id, sync_schedule="hourly", sync_error="Gmail refused the request.")

    await client.patch(f"/api/gmail/accounts/{account.id}", json={"sync_schedule": "hourly", "auto_scan": False}, headers=headers)

    assert (await load(session_maker, account.id)).sync_error is None


@pytest.mark.parametrize("body", [{"sync_schedule": "daily", "auto_scan": False}, {"sync_schedule": "hourly"}, {"auto_scan": True}, {"sync_schedule": "hourly", "auto_scan": "maybe"}])
async def test_invalid_settings_are_rejected(client, session_maker, body):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)

    assert (await client.patch(f"/api/gmail/accounts/{account.id}", json=body, headers=headers)).status_code == 422


async def test_settings_are_private_and_need_authentication(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    _, other = await register_and_login(client, OTHER)
    account = await add_account(session_maker, user_id)
    body = {"sync_schedule": "hourly", "auto_scan": True}

    assert (await client.patch(f"/api/gmail/accounts/{account.id}", json=body)).status_code == 401
    assert (await client.patch(f"/api/gmail/accounts/{account.id}", json=body, headers=other)).status_code == 404
    assert (await load(session_maker, account.id)).sync_schedule == "off"


async def test_manual_sync_records_the_time_and_clears_the_error(client, session_maker, monkeypatch):
    from app.api.routes import emails as emails_route
    from tests.test_emails import FakeProvider

    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await configure(session_maker, account.id, sync_error="Gmail refused the request.")

    async def provider(db, account):
        return FakeProvider(count=1)

    monkeypatch.setattr(emails_route, "get_provider", provider)
    assert (await client.post("/api/emails/sync", headers=headers)).status_code == 200

    saved = await load(session_maker, account.id)
    assert saved.last_synced_at is not None and saved.sync_error is None
