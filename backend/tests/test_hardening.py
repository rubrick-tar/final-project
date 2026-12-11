import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.rate_limit import expensive_rate_limiter

KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="


def test_short_jwt_secret_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+asyncpg://u:p@h/db", jwt_secret="short", token_encryption_key=KEY)


async def test_responses_carry_security_headers(client):
    response = await client.get("/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


async def test_api_responses_are_not_cached(client):
    response = await client.get("/api/users/me")

    assert response.headers["cache-control"] == "no-store"


async def test_cross_origin_requests_get_no_cors_headers(client):
    response = await client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


async def test_expensive_endpoints_are_limited_per_user(client, monkeypatch):
    monkeypatch.setattr(expensive_rate_limiter, "limit", 2)
    registered = await client.post(
        "/api/auth/register", json={"email": "limit@example.com", "password": "Passw0rdPassw0rd"}
    )
    assert registered.status_code == 201
    login = await client.post("/api/auth/login", json={"email": "limit@example.com", "password": "Passw0rdPassw0rd"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    statuses = [(await client.post("/api/emails/sync", headers=headers)).status_code for _ in range(3)]

    assert statuses[-1] == 429
    assert 429 not in statuses[:2]

