from datetime import date

from sqlalchemy import select

from app.llm.client import get_llm_provider
from app.main import app
from app.models import CaseEmail, Email, RmaCase
from tests.test_cases_service import OTHER_USER, add_message
from tests.test_emails import USER, add_account, register_and_login
from tests.test_email_reply import RecordingLLM


async def link_case(session_maker, user_id, **fields):
    async with session_maker() as session:
        case = RmaCase(user_id=user_id, number=7, **fields)
        session.add(case)
        await session.flush()
        for email in (await session.execute(select(Email).where(Email.user_id == user_id))).scalars():
            session.add(CaseEmail(case_id=case.id, email_id=email.id))
        await session.commit()


async def email_ids(session_maker):
    async with session_maker() as session:
        rows = (await session.execute(select(Email).order_by(Email.received_at))).scalars().all()
        return [row.id for row in rows]


def use_llm():
    fake = RecordingLLM(reply="We will review it.")
    app.dependency_overrides[get_llm_provider] = lambda: fake
    return fake


async def test_reply_includes_case_context_and_history(client, session_maker):
    llm = use_llm()
    try:
        user_id, headers = await register_and_login(client, USER)
        account = await add_account(session_maker, user_id)
        await add_message(session_maker, account, "m1", body="My printer broke last week", minutes=0)
        await add_message(session_maker, account, "m2", body="Here is the serial", minutes=10)
        await link_case(
            session_maker, user_id, case_type="Warranty Claim", status="Waiting for Information", customer_name="Anna",
            product_name="printer", product_model="LP-200", purchase_date=date(2026, 1, 2),
            warranty_status="Insufficient Information", warranty_reasons=["No serial number"], missing_info=["serial_number", "proof_of_purchase"],
        )
        _, second = await email_ids(session_maker)

        response = await client.post(f"/api/emails/{second}/reply", headers=headers, json={"style": "formal"})

        system, user = llm.messages
        assert response.status_code == 200
        assert "Never promise or announce" in system.content and "Tone: formal." in system.content
        assert "Case: #7" in user.content and "Product: printer LP-200" in user.content
        assert "Missing information: serial number, proof of purchase" in user.content
        assert "Earlier correspondence:" in user.content and "My printer broke last week" in user.content
        assert user.content.count("<email>") == 2
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


async def test_first_email_of_case_has_no_history_section(client, session_maker):
    llm = use_llm()
    try:
        user_id, headers = await register_and_login(client, USER)
        account = await add_account(session_maker, user_id)
        await add_message(session_maker, account, "m1")
        await link_case(session_maker, user_id)
        (only,) = await email_ids(session_maker)

        await client.post(f"/api/emails/{only}/reply", headers=headers, json={})

        assert "Earlier correspondence" not in llm.messages[1].content
        assert "Missing information: none" in llm.messages[1].content
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


async def test_case_of_another_user_is_not_used(client, session_maker):
    llm = use_llm()
    try:
        user_id, headers = await register_and_login(client, USER)
        other_id, _ = await register_and_login(client, OTHER_USER)
        account = await add_account(session_maker, user_id)
        await add_message(session_maker, account, "m1")
        (only,) = await email_ids(session_maker)
        async with session_maker() as session:
            case = RmaCase(user_id=other_id, number=1, customer_name="Secret")
            session.add(case)
            await session.flush()
            session.add(CaseEmail(case_id=case.id, email_id=only))
            await session.commit()

        await client.post(f"/api/emails/{only}/reply", headers=headers, json={})

        assert "Secret" not in llm.messages[1].content and "Case context" not in llm.messages[1].content
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)
