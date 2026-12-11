from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core.encryption import encrypt_token
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMNotConfiguredError, LLMRateLimitError, LLMUnavailableError
from app.main import app
from app.models import ConnectedAccount, Email, EmailCategory

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me"}
OTHER = {"email": "other@example.com", "password": "LongEnough123", "full_name": "Other"}


class FakeLLM:
    def __init__(self, reply='{"category": "Work", "priority": "High"}', error=None):
        self.reply = reply
        self.error = error
        self.calls = 0

    async def complete(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply


@pytest.fixture
def llm():
    fake = FakeLLM()
    app.dependency_overrides[get_llm_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_llm_provider, None)


async def login(client, user=USER):
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return UUID(registered["id"]), {"Authorization": f"Bearer {tokens['access_token']}"}


async def add_email(session_maker, user_id, message_id="m1", received_day=1):
    async with session_maker() as session:
        account = ConnectedAccount(
            user_id=user_id, email_address=f"{message_id}@gmail.com", encrypted_access_token=encrypt_token("a")
        )
        session.add(account)
        await session.flush()
        email = Email(
            user_id=user_id,
            connected_account_id=account.id,
            provider_message_id=message_id,
            sender="boss@example.com",
            subject="Report",
            snippet="Send it",
            received_at=datetime(2026, 1, received_day, tzinfo=timezone.utc),
        )
        session.add(email)
        await session.commit()
        return email.id


async def test_classify_returns_and_exposes_result_in_list_and_detail(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.post(f"/api/emails/{email_id}/classify", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"category": "Work", "priority": "High", "is_manual": False}

    detail = (await client.get(f"/api/emails/{email_id}", headers=headers)).json()
    assert (detail["category"], detail["priority"]) == ("Work", "High")
    item = (await client.get("/api/emails", headers=headers)).json()["items"][0]
    assert (item["category"], item["priority"]) == ("Work", "High")


async def test_list_shows_null_for_unclassified_emails(client, session_maker, llm):
    user_id, headers = await login(client)
    first = await add_email(session_maker, user_id, "m1", received_day=2)
    await add_email(session_maker, user_id, "m2", received_day=1)
    await client.post(f"/api/emails/{first}/classify", headers=headers)

    body = (await client.get("/api/emails", headers=headers)).json()
    assert body["total"] == 2
    assert [item["category"] for item in body["items"]] == ["Work", None]


async def test_manual_update_wins_over_later_classify(client, session_maker, llm):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)

    response = await client.put(
        f"/api/emails/{email_id}/classification", headers=headers, json={"category": "Personal", "priority": "Low"}
    )
    assert response.json() == {"category": "Personal", "priority": "Low", "is_manual": True}
    again = await client.post(f"/api/emails/{email_id}/classify", headers=headers)
    assert again.json()["category"] == "Personal"
    assert llm.calls == 0


@pytest.mark.parametrize(
    "body", [{"category": "Spam", "priority": "Low"}, {"category": "Work", "priority": "Urgent"}, {"category": "Work"}]
)
async def test_manual_update_validates_values(client, session_maker, llm, body):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    response = await client.put(f"/api/emails/{email_id}/classification", headers=headers, json=body)
    assert response.status_code == 422


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (LLMNotConfiguredError("x"), 503),
        (LLMUnavailableError("x"), 503),
        (LLMRateLimitError("x"), 429),
        (LLMError("x"), 502),
    ],
)
async def test_llm_errors_map_to_http_codes(client, session_maker, llm, error, code):
    user_id, headers = await login(client)
    email_id = await add_email(session_maker, user_id)
    llm.error = error
    response = await client.post(f"/api/emails/{email_id}/classify", headers=headers)
    assert response.status_code == code


async def test_cannot_classify_other_users_email(client, session_maker, llm):
    other_id, _ = await login(client, OTHER)
    email_id = await add_email(session_maker, other_id)
    _, headers = await login(client)

    assert (await client.post(f"/api/emails/{email_id}/classify", headers=headers)).status_code == 404
    response = await client.put(
        f"/api/emails/{email_id}/classification", headers=headers, json={"category": "Work", "priority": "Low"}
    )
    assert response.status_code == 404
    assert llm.calls == 0


async def test_unknown_email_returns_404(client, llm):
    _, headers = await login(client)
    assert (await client.post(f"/api/emails/{uuid4()}/classify", headers=headers)).status_code == 404


async def test_classification_requires_auth(client, llm):
    assert (await client.post(f"/api/emails/{uuid4()}/classify")).status_code == 401


class ScriptedLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    async def complete(self, messages):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


GOOD = '{"category": "Work", "priority": "High"}'


@pytest.fixture
def scripted():
    def install(replies):
        fake = ScriptedLLM(replies)
        app.dependency_overrides[get_llm_provider] = lambda: fake
        return fake

    yield install
    app.dependency_overrides.pop(get_llm_provider, None)


async def add_many(session_maker, user_id, count):
    return [await add_email(session_maker, user_id, f"m{index}", received_day=index + 1) for index in range(count)]


async def test_batch_classifies_newest_unclassified_first_up_to_the_limit(client, session_maker, scripted):
    user_id, headers = await login(client)
    ids = await add_many(session_maker, user_id, 5)
    fake = scripted([GOOD] * 2)

    response = await client.post("/api/emails/classify-batch", params={"limit": 2}, headers=headers)

    assert response.json() == {"classified": 2, "failed": 0, "remaining": 3, "stopped_by_limit": False}
    assert fake.calls == 2
    async with session_maker() as session:
        done = set((await session.execute(select(EmailCategory.email_id))).scalars())
    assert done == {ids[4], ids[3]}


async def test_batch_skips_manual_classified_and_spam(client, session_maker, scripted):
    user_id, headers = await login(client)
    ids = await add_many(session_maker, user_id, 3)
    async with session_maker() as session:
        session.add(EmailCategory(user_id=user_id, email_id=ids[0], category="Personal", priority="Low", is_manual=True))
        (await session.get(Email, ids[1])).is_spam = True
        await session.commit()
    fake = scripted([GOOD])

    response = await client.post("/api/emails/classify-batch", headers=headers)

    assert response.json() == {"classified": 1, "failed": 0, "remaining": 0, "stopped_by_limit": False}
    assert fake.calls == 1
    async with session_maker() as session:
        manual = await session.scalar(select(EmailCategory).where(EmailCategory.email_id == ids[0]))
    assert manual.category == "Personal" and manual.is_manual


async def test_batch_stops_on_rate_limit_and_keeps_progress(client, session_maker, scripted):
    user_id, headers = await login(client)
    await add_many(session_maker, user_id, 4)
    fake = scripted([GOOD, GOOD, LLMRateLimitError("quota")])

    response = await client.post("/api/emails/classify-batch", headers=headers)

    assert response.json() == {"classified": 2, "failed": 0, "remaining": 2, "stopped_by_limit": True}
    assert fake.calls == 3


async def test_batch_counts_invalid_answers_and_continues(client, session_maker, scripted):
    user_id, headers = await login(client)
    await add_many(session_maker, user_id, 3)
    scripted(["not json", GOOD, '{"category": "Nope", "priority": "High"}'])

    response = await client.post("/api/emails/classify-batch", headers=headers)

    assert response.json() == {"classified": 1, "failed": 2, "remaining": 2, "stopped_by_limit": False}


@pytest.mark.parametrize(
    "error, code", [(LLMNotConfiguredError("x"), 503), (LLMUnavailableError("x"), 503)]
)
async def test_batch_returns_error_when_llm_is_down(client, session_maker, scripted, error, code):
    user_id, headers = await login(client)
    await add_many(session_maker, user_id, 2)
    scripted([error])

    assert (await client.post("/api/emails/classify-batch", headers=headers)).status_code == code


@pytest.mark.parametrize("limit", [0, 21, "x"])
async def test_batch_validates_limit(client, session_maker, scripted, limit):
    _, headers = await login(client)
    scripted([])

    assert (await client.post("/api/emails/classify-batch", params={"limit": limit}, headers=headers)).status_code == 422


async def test_batch_requires_auth_and_ignores_other_users(client, session_maker, scripted):
    other_id, _ = await login(client, OTHER)
    await add_email(session_maker, other_id)
    _, headers = await login(client)
    fake = scripted([])

    assert (await client.post("/api/emails/classify-batch")).status_code == 401
    response = await client.post("/api/emails/classify-batch", headers=headers)

    assert response.json() == {"classified": 0, "failed": 0, "remaining": 0, "stopped_by_limit": False}
    assert fake.calls == 0
