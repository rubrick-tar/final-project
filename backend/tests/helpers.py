from datetime import datetime, timezone
from uuid import UUID

from app.core.encryption import encrypt_token
from app.models import ConnectedAccount, Email

USER = {"email": "me@example.com", "password": "LongEnough123", "full_name": "Me"}
OTHER = {"email": "other@example.com", "password": "LongEnough123", "full_name": "Other"}


class FakeLLM:
    def __init__(self, reply="", error=None):
        self.reply = reply
        self.error = error
        self.calls = 0

    async def complete(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply


async def login(client, user=USER):
    registered = (await client.post("/api/auth/register", json=user)).json()
    tokens = (await client.post("/api/auth/login", json=user)).json()
    return UUID(registered["id"]), {"Authorization": f"Bearer {tokens['access_token']}"}


async def add_email(session_maker, user_id, message_id="m1", received_day=1):
    async with session_maker() as session:
        account = ConnectedAccount(
            user_id=user_id, email_address=f"{message_id}@gmail.com", encrypted_access_token=encrypt_token("a")
        )
        session.add(account)
        await session.flush()
        email = Email(
            user_id=user_id,
            connected_account_id=account.id,
            provider_message_id=message_id,
            sender="boss@example.com",
            subject="Report",
            snippet="Send it",
            received_at=datetime(2026, 1, received_day, tzinfo=timezone.utc),
        )
        session.add(email)
        await session.commit()
        return email.id
