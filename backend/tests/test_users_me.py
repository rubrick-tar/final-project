from datetime import timedelta
from uuid import uuid4

from sqlalchemy import update

from app.core.security import create_access_token
from app.models import User

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me User"}


async def register_and_login(client):
    registered = (await client.post("/api/auth/register", json=USER)).json()
    tokens = (await client.post("/api/auth/login", json=USER)).json()
    return registered, {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_me_requires_authentication(client):
    response = await client.get("/api/users/me")

    assert response.status_code == 401


async def test_me_rejects_malformed_token(client):
    response = await client.get("/api/users/me", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401


async def test_me_rejects_expired_token(client):
    registered, _ = await register_and_login(client)
    expired = create_access_token(registered["id"], expires_delta=timedelta(seconds=-1))

    response = await client.get("/api/users/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401


async def test_me_rejects_token_for_nonexistent_user(client):
    token = create_access_token(str(uuid4()))

    response = await client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_me_rejects_token_with_non_uuid_subject(client):
    token = create_access_token("not-a-uuid")

    response = await client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 401


async def test_me_returns_current_user_profile(client):
    registered, headers = await register_and_login(client)

    response = await client.get("/api/users/me", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == registered["id"]
    assert body["email"] == "me@example.com"
    assert body["full_name"] == "Me User"
    assert "hashed_password" not in body


async def test_me_rejects_inactive_user(client, session_maker):
    _, headers = await register_and_login(client)
    async with session_maker() as session:
        await session.execute(update(User).values(is_active=False))
        await session.commit()

    response = await client.get("/api/users/me", headers=headers)

    assert response.status_code == 401


async def test_patch_me_updates_full_name(client):
    _, headers = await register_and_login(client)

    response = await client.patch("/api/users/me", json={"full_name": "New Name"}, headers=headers)

    assert response.status_code == 200
    assert response.json()["full_name"] == "New Name"
    profile = (await client.get("/api/users/me", headers=headers)).json()
    assert profile["full_name"] == "New Name"


async def test_patch_me_trims_name_and_clears_blank_value(client):
    _, headers = await register_and_login(client)

    trimmed = await client.patch("/api/users/me", json={"full_name": "  Padded  "}, headers=headers)
    cleared = await client.patch("/api/users/me", json={"full_name": "   "}, headers=headers)

    assert trimmed.json()["full_name"] == "Padded"
    assert cleared.json()["full_name"] is None


async def test_patch_me_without_fields_keeps_profile(client):
    _, headers = await register_and_login(client)

    response = await client.patch("/api/users/me", json={}, headers=headers)

    assert response.status_code == 200
    assert response.json()["full_name"] == "Me User"


async def test_patch_me_ignores_attempt_to_change_email_or_active_flag(client):
    registered, headers = await register_and_login(client)

    response = await client.patch(
        "/api/users/me",
        json={"email": "hacker@example.com", "is_active": False, "id": "00000000-0000-0000-0000-000000000000"},
        headers=headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "me@example.com"
    assert body["is_active"] is True
    assert body["id"] == registered["id"]


async def test_patch_me_requires_authentication(client):
    response = await client.patch("/api/users/me", json={"full_name": "Anon"})

    assert response.status_code == 401


async def test_patch_me_rejects_too_long_name(client):
    _, headers = await register_and_login(client)

    response = await client.patch("/api/users/me", json={"full_name": "x" * 256}, headers=headers)

    assert response.status_code == 422
