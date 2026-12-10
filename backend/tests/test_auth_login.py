from sqlalchemy import select, update

from app.core.security import decode_access_token, hash_refresh_token
from app.models import RefreshToken, User

USER = {"email": "login@example.com", "password": "LongEnough123"}


async def register(client):
    return await client.post("/api/auth/register", json=USER)


async def login(client, email=USER["email"], password=USER["password"]):
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def test_login_returns_token_pair(client):
    await register(client)

    response = await login(client)

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]


async def test_login_access_token_subject_is_user_id(client):
    registered = (await register(client)).json()

    body = (await login(client)).json()

    assert decode_access_token(body["access_token"]) == registered["id"]


async def test_login_stores_only_refresh_token_hash(client, session_maker):
    await register(client)

    body = (await login(client)).json()

    async with session_maker() as session:
        stored_hash = await session.scalar(select(RefreshToken.token_hash))
    assert stored_hash == hash_refresh_token(body["refresh_token"])
    assert stored_hash != body["refresh_token"]


async def test_login_email_is_case_insensitive(client):
    await register(client)

    response = await login(client, email="LOGIN@Example.COM")

    assert response.status_code == 200


async def test_login_rejects_wrong_password(client):
    await register(client)

    response = await login(client, password="WrongPassword123")

    assert response.status_code == 401


async def test_login_rejects_unknown_email(client):
    response = await login(client, email="nobody@example.com")

    assert response.status_code == 401


async def test_login_rejects_inactive_user(client, session_maker):
    await register(client)
    async with session_maker() as session:
        await session.execute(update(User).values(is_active=False))
        await session.commit()

    response = await login(client)

    assert response.status_code == 401
