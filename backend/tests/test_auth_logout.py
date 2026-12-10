from sqlalchemy import select

from app.core.security import hash_refresh_token
from app.models import RefreshToken

USER = {"email": "logout@example.com", "password": "LongEnough123"}


async def register_and_login(client):
    await client.post("/api/auth/register", json=USER)
    return (await client.post("/api/auth/login", json=USER)).json()


async def logout(client, token):
    return await client.post("/api/auth/logout", json={"refresh_token": token})


async def test_logout_returns_no_content(client):
    tokens = await register_and_login(client)

    response = await logout(client, tokens["refresh_token"])

    assert response.status_code == 204


async def test_logout_revokes_refresh_token(client, session_maker):
    tokens = await register_and_login(client)

    await logout(client, tokens["refresh_token"])

    async with session_maker() as session:
        stored = await session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(tokens["refresh_token"]))
        )
    assert stored.revoked_at is not None


async def test_refresh_fails_after_logout(client):
    tokens = await register_and_login(client)
    await logout(client, tokens["refresh_token"])

    response = await client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 401


async def test_logout_is_idempotent(client):
    tokens = await register_and_login(client)
    await logout(client, tokens["refresh_token"])

    response = await logout(client, tokens["refresh_token"])

    assert response.status_code == 204


async def test_logout_with_unknown_token_returns_no_content(client):
    response = await logout(client, "unknown-token")

    assert response.status_code == 204


async def test_logout_keeps_other_sessions_active(client):
    first = await register_and_login(client)
    second = (await client.post("/api/auth/login", json=USER)).json()

    await logout(client, first["refresh_token"])
    response = await client.post("/api/auth/refresh", json={"refresh_token": second["refresh_token"]})

    assert response.status_code == 200
