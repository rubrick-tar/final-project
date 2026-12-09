import asyncio

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import User
from app.schemas.auth import RegisterRequest


class EmailAlreadyRegisteredError(Exception):
    pass


async def register_user(db: AsyncSession, data: RegisterRequest) -> User:
    existing = await db.scalar(select(User.id).where(User.email == data.email))
    if existing is not None:
        raise EmailAlreadyRegisteredError

    hashed_password = await asyncio.to_thread(hash_password, data.password)
    user = User(email=data.email, hashed_password=hashed_password, full_name=data.full_name)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise EmailAlreadyRegisteredError
    await db.refresh(user)
    return user
