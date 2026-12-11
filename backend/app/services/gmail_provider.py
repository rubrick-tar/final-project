import base64
import logging
from html.parser import HTMLParser
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr

import httpx

from app.services.mail_provider import MailProviderError, MessageMeta

logger = logging.getLogger(__name__)

API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
TIMEOUT = 10.0
MAX_SENDER = 255
MAX_SUBJECT = 500
MAX_SNIPPET = 500
MAX_BODY = 20_000
META_FIELDS = "id,threadId,labelIds,snippet,internalDate,payload"


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("br", "p", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _find_text(payload: dict, mime_type: str) -> str | None:
    if payload.get("mimeType") == mime_type and payload.get("body", {}).get("data"):
        return _decode(payload["body"]["data"])
    for part in payload.get("parts", []):
        found = _find_text(part, mime_type)
        if found:
            return found
    return None


def extract_body(payload: dict) -> str | None:
    text = _find_text(payload, "text/plain")
    if text is None:
        html = _find_text(payload, "text/html")
        if html is None:
            return None
        parser = _TextExtractor()
        parser.feed(html)
        text = "".join(parser.parts)
    lines = [line.strip() for line in text.replace("\r", "").split("\n")]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned[:MAX_BODY] or None


def _error_message(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["message"])[:200]
    except (ValueError, KeyError, TypeError):
        return "no error message"


class GmailProvider:
    def __init__(self, access_token: str):
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def _request(self, method: str, path: str, **kwargs) -> dict:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.request(method, f"{API_URL}{path}", headers=self._headers, **kwargs)
        except httpx.HTTPError as error:
            raise MailProviderError("Gmail API is unreachable") from error
        if response.status_code != 200:
            logger.warning("Gmail API %s %s returned %s: %s", method, path, response.status_code, _error_message(response))
            raise MailProviderError(f"Gmail API returned {response.status_code}")
        return response.json()

    async def _get(self, path: str, params: dict[str, str | int]) -> dict:
        return await self._request("GET", path, params=params)

    async def list_message_ids(self, limit: int, page_token: str | None = None) -> tuple[list[str], str | None]:
        params: dict[str, str | int] = {"maxResults": limit, "includeSpamTrash": "true"}
        if page_token:
            params["pageToken"] = page_token
        data = await self._get("/messages", params)
        return [item["id"] for item in data.get("messages", [])], data.get("nextPageToken")

    async def get_message_meta(self, message_id: str) -> MessageMeta:
        data = await self._get(f"/messages/{message_id}", {"format": "full", "fields": META_FIELDS})
        payload = data.get("payload", {})
        labels = data.get("labelIds", [])
        headers = {header["name"].lower(): header["value"] for header in payload.get("headers", [])}
        return MessageMeta(
            provider_message_id=data["id"],
            thread_id=data.get("threadId"),
            sender=headers.get("from", "")[:MAX_SENDER],
            subject=headers.get("subject", "")[:MAX_SUBJECT],
            snippet=(data.get("snippet") or None) and data["snippet"][:MAX_SNIPPET],
            received_at=datetime.fromtimestamp(int(data["internalDate"]) / 1000, tz=timezone.utc),
            has_attachments=any(part.get("filename") for part in payload.get("parts", [])),
            is_read="UNREAD" not in labels,
            is_spam="SPAM" in labels,
            is_trash="TRASH" in labels,
            body=extract_body(payload),
        )

    async def reply_recipient(self, message_id: str, own_address: str) -> str:
        data = await self._get(
            f"/messages/{message_id}",
            {"format": "metadata", "metadataHeaders": ["From", "Reply-To", "To"], "fields": "payload/headers"},
        )
        headers = {header["name"].lower(): header["value"] for header in data.get("payload", {}).get("headers", [])}
        sender = headers.get("from", "")
        if headers.get("reply-to"):
            return headers["reply-to"]
        if parseaddr(sender)[1].lower() == own_address.lower():
            recipients = [address for address in getaddresses([headers.get("to", "")]) if address[1]]
            if recipients:
                return ", ".join(f"{name} <{address}>" if name else address for name, address in recipients)
        return sender

    async def create_draft(self, to: str, subject: str, body: str, thread_id: str | None) -> str:
        data = await self._request("POST", "/drafts", json={"message": _message(to, subject, body, thread_id)})
        return data["id"]

    async def send_message(self, to: str, subject: str, body: str, thread_id: str | None) -> str:
        data = await self._request("POST", "/messages/send", json=_message(to, subject, body, thread_id))
        return data["id"]


def _message(to: str, subject: str, body: str, thread_id: str | None) -> dict:
    message = EmailMessage()
    message["To"] = _single_line(to)
    message["Subject"] = _single_line(subject)
    message.set_content(body)
    data: dict = {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}
    if thread_id:
        data["threadId"] = thread_id
    return data


def _single_line(value: str) -> str:
    return " ".join(value.split())
