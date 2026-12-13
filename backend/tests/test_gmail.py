from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.encryption import decrypt_token
from app.core.security import create_access_token
from app.models import ConnectedAccount
from app.services import gmail as gmail_service

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me User"}
OTHER = {"email": "other@example.com", "password": "LongEnough123", "full_name": "Other User"}


@pytest.fixture(autouse=True)
def google_settings(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("FRONTEND_URL", "http://front.test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def google(monkeypatch):
    state = SimpleNamespace(
        tokens={"access_token": "ya29.access", "refresh_token": "1//refresh", "expires_in": 3600, "scope": "email"},
        email="gmail@example.com",
        calls=[],
    )

    async def post_token(data):
        state.calls.append(data)
        return state.tokens

    async def fetch_email(access_token):
        return state.email

    monkeypatch.setattr(gmail_service, "_post_token", post_token)
    monkeypatch.setattr(gmail_service, "_fetch_email", fetch_email)
    return state


async def register_and_login(client, user=USER):
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return registered, {"Authorization": f"Bearer {tokens['access_token']}"}


async def accounts_in_db(session_maker):
    async with session_maker() as session:
        return list((await session.execute(select(ConnectedAccount))).scalars())


async def test_connect_requires_authentication(client):
    assert (await client.get("/api/gmail/connect")).status_code == 401


async def test_connect_returns_google_url_with_signed_state(client):
    registered, headers = await register_and_login(client)

    response = await client.get("/api/gmail/connect", headers=headers)

    url = urlparse(response.json()["authorize_url"])
    query = parse_qs(url.query)
    assert url.netloc == "accounts.google.com"
    assert query["client_id"] == ["client-id"]
    assert query["access_type"] == ["offline"]
    assert gmail_service.parse_state(query["state"][0]) == UUID(registered["id"])


async def test_connect_fails_when_google_is_not_configured(client, monkeypatch):
    _, headers = await register_and_login(client)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    get_settings.cache_clear()

    assert (await client.get("/api/gmail/connect", headers=headers)).status_code == 503


def test_state_rejects_garbage_and_foreign_tokens():
    user_id = UUID(int=1)
    assert gmail_service.parse_state(gmail_service.create_state(user_id)) == user_id
    assert gmail_service.parse_state("garbage") is None
    assert gmail_service.parse_state(create_access_token(str(user_id))) is None
    assert gmail_service.parse_state(create_access_token(str(user_id), timedelta(seconds=-1))) is None


async def test_callback_stores_encrypted_tokens_and_redirects(client, session_maker, google):
    registered, _ = await register_and_login(client)
    state = gmail_service.create_state(UUID(registered["id"]))

    response = await client.get("/api/gmail/callback", params={"code": "auth-code", "state": state})

    assert response.status_code == 307
    assert response.headers["location"] == "http://front.test/settings?gmail=connected"
    assert google.calls[0]["code"] == "auth-code"
    [account] = await accounts_in_db(session_maker)
    assert str(account.user_id) == registered["id"]
    assert account.email_address == "gmail@example.com"
    assert "ya29.access" not in account.encrypted_access_token
    assert decrypt_token(account.encrypted_access_token) == "ya29.access"
    assert decrypt_token(account.encrypted_refresh_token) == "1//refresh"


@pytest.mark.parametrize("params", [{"code": "c", "state": "bad"}, {"code": "c"}, {"error": "access_denied"}])
async def test_callback_with_invalid_request_redirects_with_error(client, session_maker, google, params):
    await register_and_login(client)

    response = await client.get("/api/gmail/callback", params=params)

    assert response.headers["location"] == "http://front.test/settings?gmail=error"
    assert await accounts_in_db(session_maker) == []


async def test_callback_redirects_with_error_when_google_fails(client, session_maker, monkeypatch):
    registered, _ = await register_and_login(client)

    async def failing(data):
        raise gmail_service.GmailOAuthError("boom")

    monkeypatch.setattr(gmail_service, "_post_token", failing)
    state = gmail_service.create_state(UUID(registered["id"]))

    response = await client.get("/api/gmail/callback", params={"code": "c", "state": state})

    assert response.headers["location"] == "http://front.test/settings?gmail=error"
    assert await accounts_in_db(session_maker) == []


async def test_reconnect_updates_account_and_keeps_refresh_token(client, session_maker, google):
    registered, _ = await register_and_login(client)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c1", "state": state})
    google.tokens = {"access_token": "ya29.new", "expires_in": 3600}

    await client.get("/api/gmail/callback", params={"code": "c2", "state": state})

    [account] = await accounts_in_db(session_maker)
    assert decrypt_token(account.encrypted_access_token) == "ya29.new"
    assert decrypt_token(account.encrypted_refresh_token) == "1//refresh"


async def test_accounts_list_is_isolated_and_hides_tokens(client, google):
    registered, headers = await register_and_login(client)
    _, other_headers = await register_and_login(client, OTHER)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c", "state": state})

    mine = (await client.get("/api/gmail/accounts", headers=headers)).json()
    theirs = (await client.get("/api/gmail/accounts", headers=other_headers)).json()

    assert [item["email_address"] for item in mine] == ["gmail@example.com"]
    assert set(mine[0]) == {"id", "email_address", "created_at", "sync_schedule", "auto_scan", "last_synced_at", "sync_error"}
    assert theirs == []


async def test_disconnect_removes_own_account_and_revokes_token(client, session_maker, google, monkeypatch):
    registered, headers = await register_and_login(client)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c", "state": state})
    [account] = await accounts_in_db(session_maker)
    revoked = []

    def handler(request):
        revoked.append(request.content.decode())
        return httpx.Response(200)

    real_client = httpx.AsyncClient
    fake_httpx = SimpleNamespace(
        AsyncClient=lambda **kwargs: real_client(transport=httpx.MockTransport(handler)),
        HTTPError=httpx.HTTPError,
    )
    monkeypatch.setattr(gmail_service, "httpx", fake_httpx)

    response = await client.delete(f"/api/gmail/accounts/{account.id}", headers=headers)

    assert response.status_code == 204
    assert revoked == ["token=1%2F%2Frefresh"]
    assert await accounts_in_db(session_maker) == []


async def test_disconnect_foreign_account_returns_404(client, session_maker, google):
    registered, _ = await register_and_login(client)
    _, other_headers = await register_and_login(client, OTHER)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c", "state": state})
    [account] = await accounts_in_db(session_maker)

    response = await client.delete(f"/api/gmail/accounts/{account.id}", headers=other_headers)

    assert response.status_code == 404
    assert len(await accounts_in_db(session_maker)) == 1


async def test_expired_access_token_is_refreshed(client, session_maker, google):
    registered, _ = await register_and_login(client)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c", "state": state})
    google.tokens = {"access_token": "ya29.refreshed", "expires_in": 3600}
    async with session_maker() as session:
        account = (await session.execute(select(ConnectedAccount))).scalar_one()
        account.token_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)

        token = await gmail_service.get_valid_access_token(session, account)

        assert token == "ya29.refreshed"
        assert google.calls[-1]["grant_type"] == "refresh_token"
        assert google.calls[-1]["refresh_token"] == "1//refresh"


async def test_valid_access_token_is_not_refreshed(client, session_maker, google):
    registered, _ = await register_and_login(client)
    state = gmail_service.create_state(UUID(registered["id"]))
    await client.get("/api/gmail/callback", params={"code": "c", "state": state})
    calls_before = len(google.calls)
    async with session_maker() as session:
        account = (await session.execute(select(ConnectedAccount))).scalar_one()

        assert await gmail_service.get_valid_access_token(session, account) == "ya29.access"

    assert len(google.calls) == calls_before
