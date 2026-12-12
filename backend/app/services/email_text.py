from app.models import Email

MAX_SNIPPET_CHARS = 2000


def email_text(email: Email) -> str:
    snippet = (email.snippet or "")[:MAX_SNIPPET_CHARS]
    return f"From: {email.sender}\nSubject: {email.subject}\n\n{snippet}"
