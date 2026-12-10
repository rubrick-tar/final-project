import asyncio
from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models import RefreshToken, User


class InvalidCurrentPasswordError(Exception):
    pass


async def change_password(
    db: AsyncSession, user: User, current_password: str, new_password: str
) -> None:
    is_valid = await asyncio.to_thread(verify_password, current_password, user.hashed_password)
    if not is_valid:
        raise InvalidCurrentPasswordError

    user.hashed_password = await asyncio.to_thread(hash_password, new_password)
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await db.commit()
