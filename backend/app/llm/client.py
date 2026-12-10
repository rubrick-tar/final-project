import asyncio
from functools import lru_cache

import httpx

from app.core.config import Settings, get_settings
from app.llm.provider import (
    ChatMessage,
    LLMError,
    LLMNotConfiguredError,
    LLMRateLimitError,
    LLMUnavailableError,
)

MAX_RETRY_DELAY = 10.0


class OpenAICompatibleProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        max_concurrency: int = 2,
        timeout: float = 30,
        max_retries: int = 2,
        backoff: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff = backoff
        self._transport = transport
        self._semaphore = asyncio.Semaphore(max_concurrency)

    @property
    def configured(self) -> bool:
        return bool(self._base_url and self._api_key and self._model)

    async def complete(self, messages: list[ChatMessage]) -> str:
        if not self.configured:
            raise LLMNotConfiguredError("LLM is not configured")
        payload = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        async with self._semaphore:
            response = await self._post_with_retries(payload)
        return self._extract_text(response)

    async def _post_with_retries(self, payload: dict) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.post(f"{self._base_url}/chat/completions", json=payload, headers=headers)
                except httpx.HTTPError as error:
                    raise LLMUnavailableError("LLM request failed") from error
                if response.status_code == 429:
                    if attempt == self._max_retries:
                        raise LLMRateLimitError("LLM rate limit or quota exceeded")
                    await asyncio.sleep(self._retry_delay(response, attempt))
                    continue
                if response.status_code >= 500:
                    raise LLMUnavailableError(f"LLM provider error {response.status_code}")
                if response.status_code >= 400:
                    raise LLMError(f"LLM request rejected with status {response.status_code}")
                return response
        raise LLMUnavailableError("LLM request failed")

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        try:
            delay = float(response.headers["Retry-After"])
        except (KeyError, ValueError):
            delay = self._backoff * 2**attempt
        return min(max(delay, 0.0), MAX_RETRY_DELAY)

    @staticmethod
    def _extract_text(response: httpx.Response) -> str:
        try:
            text = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMError("Unexpected response from LLM provider") from error
        if not isinstance(text, str):
            raise LLMError("Unexpected response from LLM provider")
        return text


def build_provider(settings: Settings) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        max_concurrency=settings.llm_max_concurrency,
        timeout=settings.llm_timeout_seconds,
    )


@lru_cache
def get_llm_provider() -> OpenAICompatibleProvider:
    return build_provider(get_settings())
