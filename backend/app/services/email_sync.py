import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ConnectedAccount, Email
from app.services.mail_provider import MailProvider

PAGE_SIZE = 25
MAX_MESSAGES = 100


async def sync_emails(
    db: AsyncSession,
    account: ConnectedAccount,
    provider: MailProvider,
    max_messages: int = MAX_MESSAGES,
) -> int:
    created = 0
    seen = 0
    page_token: str | None = None
    while seen < max_messages:
        ids, page_token = await provider.list_message_ids(min(PAGE_SIZE, max_messages - seen), page_token)
        seen += len(ids)
        if not ids:
            break
        existing = set(
            (
                await db.execute(
                    select(Email.provider_message_id).where(
                        Email.connected_account_id == account.id, Email.provider_message_id.in_(ids)
                    )
                )
            ).scalars()
        )
        new_ids = [message_id for message_id in ids if message_id not in existing]
        if not new_ids:
            break
        stored = 0
        for meta in await asyncio.gather(*(provider.get_message_meta(message_id) for message_id in new_ids)):
            if meta.is_trash:
                continue
            stored += 1
            db.add(
                Email(
                    user_id=account.user_id,
                    connected_account_id=account.id,
                    provider_message_id=meta.provider_message_id,
                    thread_id=meta.thread_id,
                    sender=meta.sender,
                    subject=meta.subject,
                    snippet=meta.snippet,
                    body=meta.body,
                    received_at=meta.received_at,
                    has_attachments=meta.has_attachments,
                    is_read=meta.is_read,
                    is_spam=meta.is_spam,
                )
            )
        await db.commit()
        created += stored
        if page_token is None:
            break
    account.last_synced_at = datetime.now(timezone.utc)
    account.sync_error = None
    await db.commit()
    return created
