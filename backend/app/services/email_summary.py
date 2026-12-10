from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompt_loader import load_prompt, wrap_untrusted_email
from app.llm.provider import ChatMessage, LLMError, LLMProvider
from app.models import Email
from app.services.email_classification import email_text

MAX_SUMMARY_CHARS = 1000


async def summarize_email(db: AsyncSession, email: Email, llm: LLMProvider) -> str:
    if email.summary:
        return email.summary
    messages = [
        ChatMessage("system", load_prompt("email_summary")),
        ChatMessage("user", wrap_untrusted_email(email_text(email))),
    ]
    summary = (await llm.complete(messages)).strip()[:MAX_SUMMARY_CHARS]
    if not summary:
        raise LLMError("LLM returned an empty summary")
    email.summary = summary
    await db.commit()
    return summary
