import json
import re
import uuid
from typing import Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompt_loader import load_prompt, wrap_untrusted_email
from app.llm.provider import (
    ChatMessage,
    LLMError,
    LLMNotConfiguredError,
    LLMProvider,
    LLMRateLimitError,
    LLMUnavailableError,
)
from app.models import Email, EmailCategory

CATEGORIES = ("Work", "Personal", "Finance", "Newsletter", "Promotion", "Notification", "Other")
PRIORITIES = ("High", "Medium", "Low")
MAX_SNIPPET_CHARS = 2000
JSON_OBJECT = re.compile(r"\{.*?\}", re.DOTALL)

Category = Literal["Work", "Personal", "Finance", "Newsletter", "Promotion", "Notification", "Other"]
Priority = Literal["High", "Medium", "Low"]


class Classification(BaseModel):
    category: Category
    priority: Priority


def _canonical(value: object, allowed: tuple[str, ...]) -> object:
    if isinstance(value, str):
        for option in allowed:
            if option.lower() == value.strip().lower():
                return option
    return value


def parse_classification(text: str) -> Classification:
    match = JSON_OBJECT.search(text)
    if match is None:
        raise LLMError("LLM returned no classification")
    try:
        data = json.loads(match.group())
        return Classification(
            category=_canonical(data.get("category"), CATEGORIES),
            priority=_canonical(data.get("priority"), PRIORITIES),
        )
    except (ValueError, AttributeError, ValidationError) as error:
        raise LLMError("LLM returned an invalid classification") from error


def email_text(email: Email) -> str:
    snippet = (email.snippet or "")[:MAX_SNIPPET_CHARS]
    return f"From: {email.sender}\nSubject: {email.subject}\n\n{snippet}"


async def get_classification(db: AsyncSession, email: Email) -> EmailCategory | None:
    result = await db.execute(select(EmailCategory).where(EmailCategory.email_id == email.id))
    return result.scalar_one_or_none()


async def _save(db: AsyncSession, email: Email, value: Classification, is_manual: bool) -> EmailCategory:
    record = await get_classification(db, email)
    if record is None:
        record = EmailCategory(user_id=email.user_id, email_id=email.id)
        db.add(record)
    record.category = value.category
    record.priority = value.priority
    record.is_manual = is_manual
    await db.commit()
    await db.refresh(record)
    return record


async def classify_email(db: AsyncSession, email: Email, llm: LLMProvider) -> EmailCategory:
    existing = await get_classification(db, email)
    if existing is not None and existing.is_manual:
        return existing
    messages = [
        ChatMessage("system", load_prompt("email_classification", categories=", ".join(CATEGORIES))),
        ChatMessage("user", wrap_untrusted_email(email_text(email))),
    ]
    value = parse_classification(await llm.complete(messages))
    return await _save(db, email, value, is_manual=False)


async def set_manual_classification(db: AsyncSession, email: Email, value: Classification) -> EmailCategory:
    return await _save(db, email, value, is_manual=True)


def _unclassified(user_id: uuid.UUID):
    return (
        select(Email)
        .outerjoin(EmailCategory, EmailCategory.email_id == Email.id)
        .where(Email.user_id == user_id, Email.is_spam.is_(False), EmailCategory.id.is_(None))
    )


async def classify_unclassified(db: AsyncSession, user_id: uuid.UUID, llm: LLMProvider, limit: int) -> dict:
    query = _unclassified(user_id).order_by(Email.received_at.desc(), Email.id).limit(limit)
    emails = list((await db.execute(query)).scalars())
    classified = failed = 0
    stopped = False
    for email in emails:
        try:
            await classify_email(db, email, llm)
            classified += 1
        except LLMRateLimitError:
            stopped = True
            break
        except (LLMNotConfiguredError, LLMUnavailableError):
            raise
        except LLMError:
            failed += 1
    remaining = await db.scalar(select(func.count()).select_from(_unclassified(user_id).subquery()))
    return {"classified": classified, "failed": failed, "remaining": remaining, "stopped_by_limit": stopped}
