from datetime import datetime, timezone

import httpx

from app.services.mail_provider import MailProviderError, MessageMeta

API_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
TIMEOUT = 10.0
MAX_SENDER = 255
MAX_SUBJECT = 500
MAX_SNIPPET = 500
META_FIELDS = "id,threadId,labelIds,snippet,internalDate,payload(headers,parts(filename))"


class GmailProvider:
    def __init__(self, access_token: str):
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def _get(self, path: str, params: dict[str, str | int]) -> dict:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.get(f"{API_URL}{path}", params=params, headers=self._headers)
        except httpx.HTTPError as error:
            raise MailProviderError("Gmail API is unreachable") from error
        if response.status_code != 200:
            raise MailProviderError(f"Gmail API returned {response.status_code}")
        return response.json()

    async def list_message_ids(self, limit: int, page_token: str | None = None) -> tuple[list[str], str | None]:
        params: dict[str, str | int] = {"maxResults": limit}
        if page_token:
            params["pageToken"] = page_token
        data = await self._get("/messages", params)
        return [item["id"] for item in data.get("messages", [])], data.get("nextPageToken")

    async def get_message_meta(self, message_id: str) -> MessageMeta:
        data = await self._get(f"/messages/{message_id}", {"format": "full", "fields": META_FIELDS})
        payload = data.get("payload", {})
        headers = {header["name"].lower(): header["value"] for header in payload.get("headers", [])}
        return MessageMeta(
            provider_message_id=data["id"],
            thread_id=data.get("threadId"),
            sender=headers.get("from", "")[:MAX_SENDER],
            subject=headers.get("subject", "")[:MAX_SUBJECT],
            snippet=(data.get("snippet") or None) and data["snippet"][:MAX_SNIPPET],
            received_at=datetime.fromtimestamp(int(data["internalDate"]) / 1000, tz=timezone.utc),
            has_attachments=any(part.get("filename") for part in payload.get("parts", [])),
            is_read="UNREAD" not in data.get("labelIds", []),
        )
