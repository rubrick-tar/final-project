import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import rate_limit
from app.core.rate_limit import RateLimiter


def make_request(path="/x", host="1.2.3.4"):
    return Request({"type": "http", "path": path, "headers": [], "client": (host, 1234)})


def test_limiter_blocks_after_limit_is_reached():
    limiter = RateLimiter(limit=2, window_seconds=60)
    request = make_request()

    limiter(request)
    limiter(request)

    with pytest.raises(HTTPException) as error:
        limiter(request)
    assert error.value.status_code == 429
    assert int(error.value.headers["Retry-After"]) >= 1


def test_limiter_tracks_clients_and_paths_separately():
    limiter = RateLimiter(limit=1, window_seconds=60)

    limiter(make_request(host="1.1.1.1"))
    limiter(make_request(host="2.2.2.2"))
    limiter(make_request(path="/other", host="1.1.1.1"))


def test_limiter_allows_requests_after_window_passes(monkeypatch):
    limiter = RateLimiter(limit=1, window_seconds=60)
    request = make_request()
    clock = {"now": 1000.0}
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock["now"])

    limiter(request)
    clock["now"] += 61

    limiter(request)


async def test_login_is_rate_limited(client):
    credentials = {"email": "nobody@example.com", "password": "whatever"}

    statuses = [(await client.post("/api/auth/login", json=credentials)).status_code for _ in range(11)]

    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429


async def test_rate_limit_is_separate_per_endpoint(client):
    credentials = {"email": "nobody@example.com", "password": "whatever"}
    for _ in range(11):
        await client.post("/api/auth/login", json=credentials)

    response = await client.post("/api/auth/logout", json={"refresh_token": "x"})

    assert response.status_code == 204


async def test_non_auth_endpoints_are_not_rate_limited(client):
    for _ in range(15):
        response = await client.get("/health")

    assert response.status_code == 200
