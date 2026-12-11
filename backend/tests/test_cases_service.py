import json
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.llm.provider import LLMError, LLMRateLimitError
from app.models import CaseEmail, Email, RmaCase, WarrantyRule
from app.services.cases import case_for_thread, process_email, scan_emails
from tests.test_emails import NOW, USER, add_account, register_and_login

TODAY = date(2026, 6, 15)
OTHER_USER = {"email": "second@example.com", "password": "LongEnough123", "full_name": "Second"}


class ScriptedLLM:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    async def complete(self, messages):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def data(**values):
    base = {
        "case_type": "Warranty Claim",
        "customer_name": "Anna",
        "customer_email": "anna@example.com",
        "product_name": "printer",
        "product_model": "LP-200",
        "serial_number": None,
        "purchase_date": None,
        "has_proof_of_purchase": False,
        "issue_description": "Does not print",
        "desired_resolution": None,
    }
    base.update(values)
    return json.dumps(base)


async def add_message(session_maker, account, message_id, thread="t1", sender="Anna <anna@example.com>", body="", minutes=0, **fields):
    async with session_maker() as session:
        email = Email(
            user_id=account.user_id,
            connected_account_id=account.id,
            provider_message_id=message_id,
            thread_id=thread,
            sender=sender,
            subject="Printer",
            snippet="snippet",
            body=body or "Printer LP-200 does not print",
            received_at=NOW + timedelta(minutes=minutes),
            **fields,
        )
        session.add(email)
        await session.commit()
        return email.id


async def run(session_maker, email_id, llm):
    async with session_maker() as session:
        email = await session.get(Email, email_id)
        case = await process_email(session, email, llm, TODAY)
        return case.id if case else None


async def cases(session_maker, user_id=None):
    async with session_maker() as session:
        query = select(RmaCase).order_by(RmaCase.number)
        if user_id:
            query = query.where(RmaCase.user_id == user_id)
        return list((await session.execute(query)).scalars())


async def test_a_support_email_creates_a_numbered_case_with_a_warranty_status(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    async with session_maker() as session:
        session.add(WarrantyRule(user_id=user_id, product="printer", months=24))
        await session.commit()
    email_id = await add_message(session_maker, account, "m1", body="Printer LP-200 SN-77 does not print")

    await run(session_maker, email_id, ScriptedLLM(data(serial_number="SN-77", purchase_date="2026-01-10", has_proof_of_purchase=True)))

    (case,) = await cases(session_maker)
    assert (case.number, case.status, case.case_type) == (1, "New", "Warranty Claim")
    assert (case.customer_email, case.serial_number, case.warranty_status) == ("anna@example.com", "SN-77", "Potentially Eligible")
    assert case.missing_info == []
    async with session_maker() as session:
        assert (await session.execute(select(CaseEmail.email_id))).scalar_one() == email_id
        assert (await session.get(Email, email_id)).case_checked_at is not None


async def test_missing_data_is_listed_on_the_case(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)

    await run(session_maker, await add_message(session_maker, account, "m1"), ScriptedLLM(data()))

    (case,) = await cases(session_maker)
    assert case.warranty_status == "Insufficient Information"
    assert set(case.missing_info) == {"serial_number", "purchase_date", "proof_of_purchase"}


async def test_an_unrelated_email_creates_no_case_but_is_marked_checked(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    email_id = await add_message(session_maker, account, "m1")

    assert await run(session_maker, email_id, ScriptedLLM(data(case_type="Other"))) is None

    assert await cases(session_maker) == []
    async with session_maker() as session:
        assert (await session.get(Email, email_id)).case_checked_at is not None


async def test_a_reply_in_the_thread_joins_the_case_fills_gaps_and_reopens_review(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    first = await add_message(session_maker, account, "m1")
    first_case = await run(session_maker, first, ScriptedLLM(data()))
    async with session_maker() as session:
        (await session.get(RmaCase, first_case)).status = "Waiting for Information"
        await session.commit()
    second = await add_message(session_maker, account, "m2", body="SN-9 bought 2026-02-01, receipt attached", minutes=5)

    joined = await run(
        session_maker, second, ScriptedLLM(data(case_type="Other", serial_number="SN-9", purchase_date="2026-02-01", has_proof_of_purchase=True))
    )

    assert joined == first_case
    (case,) = await cases(session_maker)
    assert (case.status, case.serial_number, case.proof_of_purchase) == ("Under Review", "SN-9", True)
    async with session_maker() as session:
        assert len((await session.execute(select(CaseEmail))).all()) == 2


async def test_existing_values_are_not_overwritten_by_later_emails(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await run(session_maker, await add_message(session_maker, account, "m1"), ScriptedLLM(data(product_model="LP-200")))

    await run(
        session_maker,
        await add_message(session_maker, account, "m2", minutes=1),
        ScriptedLLM(data(product_model="LP-999")),
    )

    assert (await cases(session_maker))[0].product_model == "LP-200"


async def test_the_same_serial_number_and_customer_link_a_new_thread_to_the_case(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    body = "SN-5 still broken"
    first = await run(session_maker, await add_message(session_maker, account, "m1", body=body), ScriptedLLM(data(serial_number="SN-5")))

    second = await run(
        session_maker, await add_message(session_maker, account, "m2", thread="t2", body=body, minutes=1), ScriptedLLM(data(serial_number="SN-5"))
    )

    assert second == first and len(await cases(session_maker)) == 1


async def test_our_own_reply_is_attached_without_calling_the_model(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id, "gmail@example.com")
    first = await run(session_maker, await add_message(session_maker, account, "m1"), ScriptedLLM(data()))
    llm = ScriptedLLM()

    reply = await run(session_maker, await add_message(session_maker, account, "m2", sender="Me <gmail@example.com>", minutes=3), llm)

    assert reply == first and llm.calls == 0
    async with session_maker() as session:
        assert len((await session.execute(select(CaseEmail))).all()) == 2


async def test_our_own_email_outside_a_case_creates_nothing(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id, "gmail@example.com")
    llm = ScriptedLLM()

    assert await run(session_maker, await add_message(session_maker, account, "m1", sender="gmail@example.com"), llm) is None
    assert llm.calls == 0 and await cases(session_maker) == []


async def test_numbers_are_per_user_and_threads_never_cross_users(client, session_maker):
    first_id, _ = await register_and_login(client, USER)
    second_id, _ = await register_and_login(client, OTHER_USER)
    first_account = await add_account(session_maker, first_id, "one@example.com")
    second_account = await add_account(session_maker, second_id, "two@example.com")

    await run(session_maker, await add_message(session_maker, first_account, "m1"), ScriptedLLM(data()))
    await run(session_maker, await add_message(session_maker, first_account, "m2", thread="t2", minutes=1), ScriptedLLM(data(customer_email="b@example.com")))
    await run(session_maker, await add_message(session_maker, second_account, "m3"), ScriptedLLM(data()))

    assert [case.number for case in await cases(session_maker, first_id)] == [1, 2]
    assert [case.number for case in await cases(session_maker, second_id)] == [1]
    async with session_maker() as session:
        probe = await session.get(Email, await add_message(session_maker, second_account, "m4", thread="t1", minutes=9))
        assert (await case_for_thread(session, probe)).user_id == second_id


async def test_scan_processes_oldest_first_skips_spam_and_reports_counts(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    await add_message(session_maker, account, "late", thread="t2", minutes=9)
    await add_message(session_maker, account, "early", minutes=1)
    await add_message(session_maker, account, "junk", thread="t3", minutes=2, is_spam=True)
    llm = ScriptedLLM(data(), data(case_type="Other"), data())

    async with session_maker() as session:
        result = await scan_emails(session, user_id, llm, limit=2)
    assert result == {"scanned": 2, "cases_created": 1, "failed": 0, "remaining": 0, "stopped_by_limit": False}

    async with session_maker() as session:
        again = await scan_emails(session, user_id, ScriptedLLM(), limit=5)
    assert again["scanned"] == 0


async def test_scan_counts_failures_and_stops_on_the_rate_limit(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    for index in range(3):
        await add_message(session_maker, account, f"m{index}", thread=f"t{index}", minutes=index)

    async with session_maker() as session:
        result = await scan_emails(session, user_id, ScriptedLLM(LLMError("bad"), data(), LLMRateLimitError("slow")), limit=10)

    assert result["failed"] == 1 and result["scanned"] == 1 and result["stopped_by_limit"] is True
    assert result["remaining"] == 2
