from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.core.security import decode_access_token, hash_refresh_token
from app.models import RefreshToken, User

USER = {"email": "refresh@example.com", "password": "LongEnough123"}


async def register_and_login(client):
    registered = await client.post("/api/auth/register", json=USER)
    login = await client.post("/api/auth/login", json=USER)
    return registered.json(), login.json()


async def refresh(client, token):
    return await client.post("/api/auth/refresh", json={"refresh_token": token})


async def test_refresh_returns_new_token_pair(client):
    registered, tokens = await register_and_login(client)

    response = await refresh(client, tokens["refresh_token"])

    assert response.status_code == 200
    body = response.json()
    assert body["refresh_token"] != tokens["refresh_token"]
    assert decode_access_token(body["access_token"]) == registered["id"]


async def test_refresh_revokes_old_token_and_stores_new_one(client, session_maker):
    _, tokens = await register_and_login(client)

    body = (await refresh(client, tokens["refresh_token"])).json()

    async with session_maker() as session:
        old = await session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(tokens["refresh_token"]))
        )
        new = await session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(body["refresh_token"]))
        )
    assert old.revoked_at is not None
    assert new is not None
    assert new.revoked_at is None


async def test_refresh_rejects_reused_token(client):
    _, tokens = await register_and_login(client)
    await refresh(client, tokens["refresh_token"])

    response = await refresh(client, tokens["refresh_token"])

    assert response.status_code == 401


async def test_reuse_of_revoked_token_revokes_whole_chain(client):
    _, tokens = await register_and_login(client)
    rotated = (await refresh(client, tokens["refresh_token"])).json()

    await refresh(client, tokens["refresh_token"])
    response = await refresh(client, rotated["refresh_token"])

    assert response.status_code == 401


async def test_refresh_rejects_unknown_token(client):
    response = await refresh(client, "unknown-token")

    assert response.status_code == 401


async def test_refresh_rejects_expired_token(client, session_maker):
    _, tokens = await register_and_login(client)
    async with session_maker() as session:
        await session.execute(
            update(RefreshToken).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
        )
        await session.commit()

    response = await refresh(client, tokens["refresh_token"])

    assert response.status_code == 401


async def test_refresh_rejects_inactive_user(client, session_maker):
    _, tokens = await register_and_login(client)
    async with session_maker() as session:
        await session.execute(update(User).values(is_active=False))
        await session.commit()

    response = await refresh(client, tokens["refresh_token"])

    assert response.status_code == 401
