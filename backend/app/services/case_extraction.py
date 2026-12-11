import json
import re
from datetime import date, datetime
from email.utils import parseaddr
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.agent.prompt_loader import load_prompt, wrap_untrusted_email
from app.llm.provider import ChatMessage, LLMError, LLMProvider
from app.models import Email

CASE_TYPES = (
    "Warranty Claim",
    "Return Request",
    "Repair Status Inquiry",
    "Replacement Request",
    "Warranty Inquiry",
    "Other",
)
CaseType = Literal[
    "Warranty Claim", "Return Request", "Repair Status Inquiry", "Replacement Request", "Warranty Inquiry", "Other"
]
CASE_CREATING_TYPES = CASE_TYPES[:4]
MAX_TEXT_CHARS = 6000
JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)
EMPTY_VALUES = {"", "null", "none", "n/a", "na", "unknown", "-", "не вказано", "невідомо"}
EMAIL_ADDRESS = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FIELD_LIMITS = {
    "customer_name": 255,
    "customer_email": 255,
    "product_name": 255,
    "product_model": 255,
    "serial_number": 128,
    "issue_description": 2000,
    "desired_resolution": 1000,
}


class CaseExtraction(BaseModel):
    case_type: CaseType
    customer_name: str | None = None
    customer_email: str | None = None
    product_name: str | None = None
    product_model: str | None = None
    serial_number: str | None = None
    purchase_date: date | None = None
    has_proof_of_purchase: bool = False
    issue_description: str | None = None
    desired_resolution: str | None = None


def _clean(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return None if text.lower() in EMPTY_VALUES else text[:limit]


def _case_type(value: object) -> object:
    if isinstance(value, str):
        for option in CASE_TYPES:
            if option.lower() == value.strip().lower():
                return option
    return value


def _date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    for pattern in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            continue
    return None


def _flag(value: object) -> bool:
    return value is True or (isinstance(value, str) and value.strip().lower() == "true")


def _compact(text: str) -> str:
    return re.sub(r"[\s\-_./]", "", text).lower()


def email_text(email: Email) -> str:
    body = (email.body or email.snippet or "")[:MAX_TEXT_CHARS]
    return f"From: {email.sender}\nSubject: {email.subject}\n\n{body}"


def parse_extraction(text: str, source: str, sender: str) -> CaseExtraction:
    match = JSON_OBJECT.search(text)
    if match is None:
        raise LLMError("LLM returned no case data")
    try:
        data = json.loads(match.group())
        if not isinstance(data, dict):
            raise ValueError("not an object")
        fields = {name: _clean(data.get(name), limit) for name, limit in FIELD_LIMITS.items()}
        name, address = parseaddr(sender)
        if fields["customer_email"] is not None and not EMAIL_ADDRESS.match(fields["customer_email"]):
            fields["customer_email"] = None
        serial = fields["serial_number"]
        if serial is not None and _compact(serial) not in _compact(source):
            fields["serial_number"] = None
        fields["customer_email"] = fields["customer_email"] or (address if EMAIL_ADDRESS.match(address) else None)
        fields["customer_name"] = fields["customer_name"] or _clean(name, 255)
        return CaseExtraction(
            case_type=_case_type(data.get("case_type")),
            purchase_date=_date(data.get("purchase_date")),
            has_proof_of_purchase=_flag(data.get("has_proof_of_purchase")),
            **fields,
        )
    except (ValueError, ValidationError) as error:
        raise LLMError("LLM returned invalid case data") from error


async def extract_case_data(email: Email, llm: LLMProvider) -> CaseExtraction:
    text = email_text(email)
    messages = [
        ChatMessage("system", load_prompt("case_extraction", case_types=", ".join(CASE_TYPES))),
        ChatMessage("user", wrap_untrusted_email(text)),
    ]
    return parse_extraction(await llm.complete(messages), text, email.sender)
