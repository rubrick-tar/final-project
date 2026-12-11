from typing import Literal

from app.agent.prompt_loader import load_prompt, wrap_untrusted_email
from app.llm.provider import ChatMessage, LLMError, LLMProvider
from app.models import Email
from app.services.email_classification import email_text

ReplyStyle = Literal["formal", "neutral", "friendly"]
MAX_REPLY_CHARS = 4000


async def generate_reply(email: Email, style: ReplyStyle, llm: LLMProvider, case_context: str | None = None) -> str:
    prompt = "case_reply" if case_context else "reply_generation"
    user = wrap_untrusted_email(email_text(email))
    if case_context:
        user += "\n\nCase context:\n" + wrap_untrusted_email(case_context)
    messages = [ChatMessage("system", load_prompt(prompt, style=style)), ChatMessage("user", user)]
    reply = (await llm.complete(messages)).strip()[:MAX_REPLY_CHARS]
    if not reply:
        raise LLMError("LLM returned an empty reply")
    return reply


def reply_subject(subject: str) -> str:
    return subject if subject.lower().startswith("re:") else f"Re: {subject}".strip()
