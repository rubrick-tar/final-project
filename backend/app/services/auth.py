import asyncio
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas.auth import RegisterRequest, TokenPair

DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRefreshTokenError(Exception):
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


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    user = await db.scalar(select(User).where(User.email == email))
    hashed_password = user.hashed_password if user is not None else DUMMY_PASSWORD_HASH
    is_valid = await asyncio.to_thread(verify_password, password, hashed_password)
    if user is None or not is_valid or not user.is_active:
        raise InvalidCredentialsError
    return user


async def issue_token_pair(db: AsyncSession, user: User) -> TokenPair:
    settings = get_settings()
    refresh_token, token_hash = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
        )
    )
    await db.commit()
    return TokenPair(
        access_token=create_access_token(str(user.id)),
        refresh_token=refresh_token,
    )


async def rotate_refresh_token(db: AsyncSession, raw_token: str) -> TokenPair:
    token_hash = hash_refresh_token(raw_token)
    stored = await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    if stored is None:
        raise InvalidRefreshTokenError

    now = datetime.now(timezone.utc)
    if stored.revoked_at is not None:
        await db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await db.commit()
        raise InvalidRefreshTokenError
    if stored.expires_at <= now:
        raise InvalidRefreshTokenError

    user = await db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError

    stored.revoked_at = now
    return await issue_token_pair(db, user)


async def revoke_refresh_token(db: AsyncSession, raw_token: str) -> None:
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(raw_token),
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await db.commit()
