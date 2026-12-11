import base64
import json
from email import message_from_bytes
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.api.routes import emails as emails_route
from app.models import Email
from app.services import gmail_provider
from app.services.email_reply import MAX_REPLY_CHARS, reply_subject
from app.services.gmail_provider import GmailProvider
from app.services.mail_provider import MailProviderError
from tests.test_classification_routes import OTHER, add_email, login


class DraftProvider:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []
        self.sent = []

    async def reply_recipient(self, message_id, own_address):
        if self.fail:
            raise MailProviderError("down")
        return "boss@example.com"

    async def create_draft(self, to, subject, body, thread_id):
        if self.fail:
            raise MailProviderError("down")
        self.calls.append((to, subject, body, thread_id))
        return "d1"

    async def send_message(self, to, subject, body, thread_id):
        if self.fail:
            raise MailProviderError("down")
        self.sent.append((to, subject, body, thread_id))
        return "s1"


@pytest.fixture
def provider(monkeypatch):
    fake = DraftProvider()

    async def fake_get_provider(db, account):
        return fake

    monkeypatch.setattr(emails_route, "get_provider", fake_get_provider)
    return fake


async def test_draft_is_saved_as_reply(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/draft", headers=headers, json={"body": "  Sure.  "})

    assert response.status_code == 201
    assert response.json() == {"draft_id": "d1"}
    assert provider.calls == [("boss@example.com", "Re: Report", "Sure.", None)]


@pytest.mark.parametrize("body", [{}, {"body": "   "}, {"body": "x" * (MAX_REPLY_CHARS + 1)}])
async def test_draft_validates_body(client, session_maker, provider, body):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    assert (await client.post(f"/api/emails/{email_id}/draft", headers=headers, json=body)).status_code == 422
    assert provider.calls == []


async def test_draft_provider_failure_returns_502(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    provider.fail = True
    assert (await client.post(f"/api/emails/{email_id}/draft", headers=headers, json={"body": "Hi"})).status_code == 502


async def test_cannot_draft_reply_to_other_users_email(client, session_maker, provider):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)
    assert (await client.post(f"/api/emails/{email_id}/draft", headers=headers, json={"body": "Hi"})).status_code == 404
    assert provider.calls == []


async def test_draft_requires_auth(client):
    assert (await client.post(f"/api/emails/{uuid4()}/draft", json={"body": "Hi"})).status_code == 401


@pytest.mark.parametrize(("subject", "expected"), [("Report", "Re: Report"), ("RE: Report", "RE: Report"), ("", "Re:")])
def test_reply_subject(subject, expected):
    assert reply_subject(subject) == expected


async def test_gmail_provider_posts_draft_in_thread_without_header_injection(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"id": "draft-1"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_provider,
        "httpx",
        SimpleNamespace(
            AsyncClient=lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
            HTTPError=httpx.HTTPError,
        ),
    )

    draft_id = await GmailProvider("token").create_draft(
        "Boss <boss@example.com>\r\nBcc: spy@example.com", "Re: Report\nBcc: x", "Привіт", "t1"
    )

    assert draft_id == "draft-1"
    [request] = requests
    assert request.method == "POST" and request.url.path.endswith("/drafts")
    assert request.headers["Authorization"] == "Bearer token"
    payload = json.loads(request.content)["message"]
    assert payload["threadId"] == "t1"
    message = message_from_bytes(base64.urlsafe_b64decode(payload["raw"]))
    assert message["Bcc"] is None
    assert message["To"] == "Boss <boss@example.com> Bcc: spy@example.com"
    assert message["Subject"] == "Re: Report Bcc: x"
    assert message.get_payload(decode=True).decode(message.get_content_charset()).strip() == "Привіт"


async def test_send_requires_explicit_confirmation(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    for body in [{"body": "Hi"}, {"body": "Hi", "confirm": False}, {"body": "Hi", "confirm": "yes"}]:
        assert (await client.post(f"/api/emails/{email_id}/send", headers=headers, json=body)).status_code == 422
    assert provider.sent == []


async def test_send_replies_in_thread(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/send", headers=headers, json={"body": " Done. ", "confirm": True})

    assert response.status_code == 200
    assert response.json() == {"message_id": "s1"}
    assert provider.sent == [("boss@example.com", "Re: Report", "Done.", None)]
    assert provider.calls == []


async def test_send_provider_failure_and_isolation(client, session_maker, provider):
    other_id, _ = await login(client, OTHER)
    other_email = await add_email(session_maker, other_id)
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id, "m2")
    body = {"body": "Hi", "confirm": True}

    assert (await client.post(f"/api/emails/{other_email}/send", headers=headers, json=body)).status_code == 404
    provider.fail = True
    assert (await client.post(f"/api/emails/{email_id}/send", headers=headers, json=body)).status_code == 502
    assert (await client.post(f"/api/emails/{uuid4()}/send", json=body)).status_code == 401


async def test_gmail_provider_sends_message_in_thread(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"id": "msg-1"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        gmail_provider,
        "httpx",
        SimpleNamespace(
            AsyncClient=lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
            HTTPError=httpx.HTTPError,
        ),
    )

    assert await GmailProvider("token").send_message("boss@example.com", "Re: Report", "Done", "t1") == "msg-1"
    [request] = requests
    assert request.method == "POST" and request.url.path.endswith("/messages/send")
    payload = json.loads(request.content)
    assert payload["threadId"] == "t1"
    message = message_from_bytes(base64.urlsafe_b64decode(payload["raw"]))
    assert (message["To"], message["Subject"]) == ("boss@example.com", "Re: Report")


async def test_gmail_error_is_logged_without_credentials(monkeypatch, caplog):
    real_client = httpx.AsyncClient
    handler = lambda request: httpx.Response(403, json={"error": {"message": "Insufficient Permission"}})
    monkeypatch.setattr(
        gmail_provider,
        "httpx",
        SimpleNamespace(
            AsyncClient=lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
            HTTPError=httpx.HTTPError,
        ),
    )

    with caplog.at_level("WARNING"), pytest.raises(MailProviderError):
        await GmailProvider("secret-token").send_message("boss@example.com", "Re: Report", "Done", None)

    assert "403" in caplog.text and "Insufficient Permission" in caplog.text
    assert "secret-token" not in caplog.text


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"From": "Boss <boss@example.com>", "To": "me@example.com"}, "Boss <boss@example.com>"),
        ({"From": "Boss <boss@example.com>", "Reply-To": "team@example.com"}, "team@example.com"),
        ({"From": "Me <ME@example.com>", "To": "Ann <ann@example.com>, bob@example.com"}, "Ann <ann@example.com>, bob@example.com"),
        ({"From": "me@example.com"}, "me@example.com"),
    ],
)
async def test_reply_goes_to_the_other_party(monkeypatch, headers, expected):
    real_client = httpx.AsyncClient
    payload = {"payload": {"headers": [{"name": name, "value": value} for name, value in headers.items()]}}
    handler = lambda request: httpx.Response(200, json=payload)
    monkeypatch.setattr(
        gmail_provider,
        "httpx",
        SimpleNamespace(
            AsyncClient=lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
            HTTPError=httpx.HTTPError,
        ),
    )

    assert await GmailProvider("token").reply_recipient("m1", "me@example.com") == expected


async def mark_spam(session_maker, email_id):
    async with session_maker() as session:
        (await session.get(Email, email_id)).is_spam = True
        await session.commit()


@pytest.mark.parametrize("action", ["draft", "send"])
async def test_cannot_reply_to_spam(client, session_maker, provider, action):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    await mark_spam(session_maker, email_id)
    body = {"body": "Hi", "confirm": True} if action == "send" else {"body": "Hi"}

    response = await client.post(f"/api/emails/{email_id}/{action}", headers=headers, json=body)

    assert response.status_code == 409
    assert provider.calls == [] and provider.sent == []


async def test_draft_uses_custom_subject(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(
        f"/api/emails/{email_id}/draft", headers=headers, json={"body": "Sure.", "subject": "  Quarterly numbers  "}
    )

    assert response.status_code == 201
    assert provider.calls == [("boss@example.com", "Quarterly numbers", "Sure.", None)]


async def test_send_uses_custom_subject(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(
        f"/api/emails/{email_id}/send", headers=headers, json={"body": "Done", "subject": "New topic", "confirm": True}
    )

    assert response.status_code == 200
    assert provider.sent == [("boss@example.com", "New topic", "Done", None)]


@pytest.mark.parametrize("subject", ["", "   ", "x" * 256])
async def test_invalid_subject_is_rejected(client, session_maker, provider, subject):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/draft", headers=headers, json={"body": "Hi", "subject": subject})

    assert response.status_code == 422
    assert provider.calls == []


async def test_missing_subject_falls_back_to_reply_subject(client, session_maker, provider):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    await client.post(f"/api/emails/{email_id}/send", headers=headers, json={"body": "Done", "confirm": True})

    assert provider.sent[0][1] == "Re: Report"
