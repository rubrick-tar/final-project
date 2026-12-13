import re

from app.models import Email

MAX_TEXT_CHARS = 6000
QUOTE_HEADER = re.compile(
    r"^(.{1,200} (wrote|написав|написала|пише):|-{3,}\s*(original message|forwarded message)\s*-{3,}|--)$",
    re.IGNORECASE,
)


def email_body(email: Email) -> str:
    raw = email.body or email.snippet or ""
    kept = []
    for line in raw.splitlines():
        if QUOTE_HEADER.match(line.strip()):
            break
        if not line.lstrip().startswith(">"):
            kept.append(line)
    return ("\n".join(kept).strip() or raw)[:MAX_TEXT_CHARS]


def email_text(email: Email) -> str:
    return f"From: {email.sender}\nSubject: {email.subject}\n\n{email_body(email)}"
