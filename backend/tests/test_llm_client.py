import asyncio
import json

import httpx
import pytest

from app.core.config import Settings
from app.llm.client import OpenAICompatibleProvider, build_provider
from app.llm.provider import (
    ChatMessage,
    LLMError,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMUnavailableError,
)

MESSAGES = [ChatMessage("system", "Be brief."), ChatMessage("user", "Hello")]


def ok(text="Hi there"):
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": text}}]})


def make(handler, **kwargs):
    defaults = {"base_url": "https://llm.test/v1/", "api_key": "secret-key", "model": "m1", "backoff": 0}
    return OpenAICompatibleProvider(**{**defaults, **kwargs}, transport=httpx.MockTransport(handler))


async def test_returns_completion_text_and_sends_expected_request():
    seen = []

    def handler(request):
        seen.append(request)
        return ok()

    assert await make(handler).complete(MESSAGES) == "Hi there"
    request = seen[0]
    assert str(request.url) == "https://llm.test/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer secret-key"
    body = json.loads(request.content)
    assert body["model"] == "m1"
    assert body["messages"] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hello"},
    ]


@pytest.mark.parametrize("field", ["base_url", "api_key", "model"])
async def test_not_configured_raises_without_calling_api(field):
    calls = []

    def handler(request):
        calls.append(request)
        return ok()

    with pytest.raises(LLMNotConfiguredError):
        await make(handler, **{field: ""}).complete(MESSAGES)
    assert calls == []


async def test_retries_on_429_then_succeeds():
    responses = [httpx.Response(429), httpx.Response(429), ok("done")]

    def handler(request):
        return responses.pop(0)

    assert await make(handler).complete(MESSAGES) == "done"
    assert responses == []


async def test_raises_rate_limit_after_retries_exhausted():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429)

    with pytest.raises(LLMRateLimitError):
        await make(handler, max_retries=2).complete(MESSAGES)
    assert len(calls) == 3


async def test_respects_retry_after_header(monkeypatch):
    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    responses = [httpx.Response(429, headers={"Retry-After": "3"}), ok()]
    await make(lambda request: responses.pop(0)).complete(MESSAGES)
    assert delays == [3.0]


async def test_retry_delay_is_capped(monkeypatch):
    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    responses = [httpx.Response(429, headers={"Retry-After": "9999"}), ok()]
    await make(lambda request: responses.pop(0)).complete(MESSAGES)
    assert delays == [10.0]


async def test_server_error_is_unavailable_and_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    with pytest.raises(LLMUnavailableError):
        await make(handler).complete(MESSAGES)
    assert len(calls) == 1


async def test_timeout_is_unavailable():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMUnavailableError):
        await make(handler).complete(MESSAGES)


@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_client_error_is_rejected_without_leaking_key(status):
    with pytest.raises(LLMError) as info:
        await make(lambda request: httpx.Response(status)).complete(MESSAGES)
    assert str(status) in str(info.value)
    assert "secret-key" not in str(info.value)


@pytest.mark.parametrize(
    "body",
    [{}, {"choices": []}, {"choices": [{"message": {}}]}, {"choices": [{"message": {"content": None}}]}],
)
async def test_malformed_response_raises_llm_error(body):
    with pytest.raises(LLMError):
        await make(lambda request: httpx.Response(200, json=body)).complete(MESSAGES)


async def test_non_json_response_raises_llm_error():
    with pytest.raises(LLMError):
        await make(lambda request: httpx.Response(200, text="<html>")).complete(MESSAGES)


async def test_limits_parallel_requests():
    active = 0
    peak = 0
    gate = asyncio.Event()

    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await gate.wait()
            active -= 1
            return ok()

    provider = OpenAICompatibleProvider("https://llm.test/v1", "k", "m", max_concurrency=2, transport=SlowTransport())
    tasks = [asyncio.create_task(provider.complete(MESSAGES)) for _ in range(5)]
    await asyncio.sleep(0.05)
    assert peak == 2
    gate.set()
    assert await asyncio.gather(*tasks) == ["Hi there"] * 5
    assert peak == 2


def test_build_provider_uses_settings():
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://u:p@h/db",
        jwt_secret="s-secret-with-at-least-32-characters!",
        token_encryption_key="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        llm_base_url="https://llm.test/v1",
        llm_api_key="k",
        llm_model="m",
    )
    assert build_provider(settings).configured is True
    assert build_provider(settings.model_copy(update={"llm_api_key": ""})).configured is False
