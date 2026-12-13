from types import SimpleNamespace

import pytest

from app.llm.client import get_llm_provider
from app.main import app
from app.models import CaseEmail, RmaCase
from app.services.email_text import MAX_TEXT_CHARS, email_body, email_text
from tests.test_emails import USER, add_account, add_email, register_and_login


class RecordingLLM:
    def __init__(self, reply="ok"):
        self.reply = reply
        self.sent = []

    async def complete(self, messages):
        self.sent.append(messages)
        return self.reply


def message(body, snippet="short preview"):
    return SimpleNamespace(sender="a@example.com", subject="Printer", body=body, snippet=snippet)


def test_body_is_used_instead_of_the_snippet():
    assert email_body(message("Full text\nSecond line")) == "Full text\nSecond line"
    assert email_body(message(None)) == "short preview"
    assert email_body(message(None, None)) == ""


def test_text_has_sender_subject_and_body():
    assert email_text(message("Hello")) == "From: a@example.com\nSubject: Printer\n\nHello"


@pytest.mark.parametrize(
    "marker",
    [
        "On Mon, 3 Mar 2026 at 10:00, Support <help@example.com> wrote:",
        "пн, 3 бер. 2026 р. о 10:00 Support <help@example.com> пише:",
        "Support <help@example.com> написав:",
        "-----Original Message-----",
    ],
)
def test_quoted_history_is_cut_off(marker):
    body = f"Printer broke.\nSerial ABC123.\n{marker}\nOld question\nOld serial XYZ999"

    assert email_body(message(body)) == "Printer broke.\nSerial ABC123."


def test_quote_marks_and_signature_are_removed():
    body = "Printer broke.\n> old text\n>> older\nThanks\n--\nOksana, +380 00 000 00 00"

    assert email_body(message(body)) == "Printer broke.\nThanks"


def test_an_email_that_is_only_a_quote_is_kept_whole():
    body = "> everything is quoted\n> nothing else"

    assert email_body(message(body)) == body


def test_the_text_is_limited():
    assert len(email_body(message("x" * (MAX_TEXT_CHARS + 500)))) == MAX_TEXT_CHARS


async def test_summary_and_reply_read_the_whole_email(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "m1", snippet="preview only", body="Line one\nSerial E73512K4N901 is at the end")
    fake = RecordingLLM("Done")
    app.dependency_overrides[get_llm_provider] = lambda: fake
    try:
        assert (await client.post(f"/api/emails/{email.id}/summary", headers=headers)).status_code == 200
        assert (await client.post(f"/api/emails/{email.id}/reply", headers=headers, json={})).status_code == 200
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)

    assert len(fake.sent) == 2
    for messages in fake.sent:
        sent = "\n".join(item.content for item in messages)
        assert "E73512K4N901" in sent and "preview only" not in sent


async def test_email_detail_returns_the_body_but_the_list_does_not(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "m1", body="The whole text")

    detail = (await client.get(f"/api/emails/{email.id}", headers=headers)).json()
    listed = (await client.get("/api/emails", headers=headers)).json()["items"][0]

    assert detail["body"] == "The whole text" and "body" not in listed


async def test_case_detail_returns_the_body_of_linked_emails(client, session_maker):
    user_id, headers = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "m1", body="Complete message")
    async with session_maker() as session:
        case = RmaCase(user_id=user_id, number=1)
        session.add(case)
        await session.flush()
        session.add(CaseEmail(case_id=case.id, email_id=email.id))
        await session.commit()
        case_id = case.id

    detail = (await client.get(f"/api/cases/{case_id}", headers=headers)).json()

    assert detail["emails"][0]["body"] == "Complete message"
