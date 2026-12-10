from dataclasses import dataclass
from typing import Literal, Protocol


class LLMError(Exception):
    pass


class LLMNotConfiguredError(LLMError):
    pass


class LLMUnavailableError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


class LLMStepLimitError(LLMError):
    pass


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(Protocol):
    async def complete(self, messages: list[ChatMessage]) -> str: ...
