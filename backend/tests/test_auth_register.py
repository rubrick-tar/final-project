from sqlalchemy import select

from app.models import User

VALID_PAYLOAD = {
    "email": "User@Example.com",
    "password": "LongEnough123",
    "full_name": "Test User",
}


async def test_register_creates_user(client):
    response = await client.post("/api/auth/register", json=VALID_PAYLOAD)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "user@example.com"
    assert body["full_name"] == "Test User"
    assert body["is_active"] is True
    assert "password" not in body
    assert "hashed_password" not in body


async def test_register_stores_hashed_password(client, session_maker):
    await client.post("/api/auth/register", json=VALID_PAYLOAD)

    async with session_maker() as session:
        user = await session.scalar(select(User).where(User.email == "user@example.com"))

    assert user is not None
    assert user.hashed_password != VALID_PAYLOAD["password"]
    assert user.hashed_password.startswith("$argon2")


async def test_register_rejects_duplicate_email_case_insensitively(client):
    await client.post("/api/auth/register", json=VALID_PAYLOAD)

    response = await client.post(
        "/api/auth/register",
        json={**VALID_PAYLOAD, "email": "USER@example.COM"},
    )

    assert response.status_code == 409


async def test_register_rejects_weak_password(client):
    response = await client.post(
        "/api/auth/register",
        json={**VALID_PAYLOAD, "password": "weakpassword"},
    )

    assert response.status_code == 422


async def test_register_rejects_invalid_email(client):
    response = await client.post(
        "/api/auth/register",
        json={**VALID_PAYLOAD, "email": "not-an-email"},
    )

    assert response.status_code == 422
