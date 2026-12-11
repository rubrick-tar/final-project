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



async def auth_headers(client, email="fuzz@example.com"):
    await client.post("/api/auth/register", json={"email": email, "password": "Passw0rdPassw0rd"})
    login = await client.post("/api/auth/login", json={"email": email, "password": "Passw0rdPassw0rd"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.mark.parametrize("path", ["/api/tasks", "/api/emails"])
async def test_huge_offset_is_rejected(client, path):
    response = await client.get(path, params={"offset": 10**20}, headers=await auth_headers(client))

    assert response.status_code == 422


@pytest.mark.parametrize(
    "body",
    [{"title": "a\u0000b"}, {"title": "x", "due_date": "0001-01-01T00:00:00+14:00"}],
)
async def test_values_postgres_cannot_store_are_rejected_not_500(client, body):
    response = await client.post("/api/tasks", json=body, headers=await auth_headers(client))

    assert response.status_code == 422


async def test_nul_byte_in_filter_is_rejected_not_500(client):
    response = await client.get("/api/emails", params={"sender": "a\u0000b"}, headers=await auth_headers(client))

    assert response.status_code == 422
