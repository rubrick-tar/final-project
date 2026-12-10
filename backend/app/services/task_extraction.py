import json
import re
from datetime import UTC, datetime

from pydantic import ValidationError

from app.agent.prompt_loader import load_prompt, wrap_untrusted_email
from app.llm.provider import ChatMessage, LLMError, LLMProvider
from app.models import Email
from app.schemas.task import TaskSuggestion
from app.services.email_classification import email_text

MAX_SUGGESTIONS = 5
JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def _utc(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


def parse_suggestions(text: str) -> list[TaskSuggestion]:
    match = JSON_OBJECT.search(text)
    if match is None:
        raise LLMError("LLM returned no tasks")
    try:
        items = json.loads(match.group())["tasks"]
        if not isinstance(items, list):
            raise TypeError
    except (ValueError, KeyError, TypeError) as error:
        raise LLMError("LLM returned an invalid task list") from error
    suggestions = []
    for item in items:
        try:
            suggestion = TaskSuggestion.model_validate(item)
        except ValidationError:
            continue
        suggestion.due_date = _utc(suggestion.due_date)
        suggestions.append(suggestion)
    return suggestions[:MAX_SUGGESTIONS]


async def extract_tasks(email: Email, llm: LLMProvider) -> list[TaskSuggestion]:
    system = load_prompt("task_extraction", today=datetime.now(UTC).date().isoformat(), max_tasks=str(MAX_SUGGESTIONS))
    messages = [ChatMessage("system", system), ChatMessage("user", wrap_untrusted_email(email_text(email)))]
    return parse_suggestions(await llm.complete(messages))
