from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import CaseEmail, Email, RmaCase, User, WarrantyRule
from tests.test_emails import NOW, add_account, add_email, register_and_login

USER = {"email": "rma@example.com", "password": "LongEnough123", "full_name": "Rma User"}


async def add_case(session, user_id, number=1, **values):
    case = RmaCase(user_id=user_id, number=number, **values)
    session.add(case)
    await session.commit()
    await session.refresh(case)
    return case


async def test_case_has_safe_defaults_and_stores_extracted_fields(client, session_maker):
    user_id, _ = await register_and_login(client, USER)

    async with session_maker() as session:
        case = await add_case(
            session,
            user_id,
            customer_email="anna@example.com",
            serial_number="SN-1",
            purchase_date=date(2026, 1, 5),
            missing_info=["proof_of_purchase"],
        )
        await session.refresh(case)

    assert (case.case_type, case.status, case.proof_of_purchase) == ("Other", "New", False)
    assert case.missing_info == ["proof_of_purchase"] and case.purchase_date == date(2026, 1, 5)
    assert case.created_at is not None


async def test_case_number_is_unique_per_user_only(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    other_id, _ = await register_and_login(
        client, {"email": "second@example.com", "password": "LongEnough123", "full_name": "Second"}
    )

    async with session_maker() as session:
        await add_case(session, user_id, number=1)
        await add_case(session, other_id, number=1)
        with pytest.raises(IntegrityError):
            await add_case(session, user_id, number=1)


async def test_an_email_belongs_to_one_case_and_cascades(client, session_maker):
    user_id, _ = await register_and_login(client, USER)
    account = await add_account(session_maker, user_id)
    email = await add_email(session_maker, account, "a")

    async with session_maker() as session:
        first = await add_case(session, user_id, number=1)
        second = await add_case(session, user_id, number=2)
        first_id, second_id = first.id, second.id
        session.add(CaseEmail(case_id=first_id, email_id=email.id))
        await session.commit()
        session.add(CaseEmail(case_id=second_id, email_id=email.id))
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        await session.delete(await session.get(RmaCase, first_id))
        await session.commit()
        assert (await session.execute(select(CaseEmail))).first() is None
        assert await session.get(Email, email.id) is not None


async def test_deleting_a_user_removes_cases_and_rules(client, session_maker):
    user_id, _ = await register_and_login(client, USER)

    async with session_maker() as session:
        await add_case(session, user_id)
        session.add(WarrantyRule(user_id=user_id, product="Printers", months=24))
        await session.commit()
        await session.delete(await session.get(User, user_id))
        await session.commit()

        assert (await session.execute(select(RmaCase))).first() is None
        assert (await session.execute(select(WarrantyRule))).first() is None
