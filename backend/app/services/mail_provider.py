from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class MailProviderError(Exception):
    pass


@dataclass
class MessageMeta:
    provider_message_id: str
    thread_id: str | None
    sender: str
    subject: str
    snippet: str | None
    received_at: datetime
    has_attachments: bool
    is_read: bool
    is_spam: bool = False
    is_trash: bool = False
    body: str | None = None


class MailProvider(Protocol):
    async def list_message_ids(self, limit: int, page_token: str | None = None) -> tuple[list[str], str | None]: ...

    async def get_message_meta(self, message_id: str) -> MessageMeta: ...

    async def reply_recipient(self, message_id: str, own_address: str) -> str: ...

    async def create_draft(self, to: str, subject: str, body: str, thread_id: str | None) -> str: ...

    async def send_message(self, to: str, subject: str, body: str, thread_id: str | None) -> str: ...
