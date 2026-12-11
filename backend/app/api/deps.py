from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import expensive_rate_limiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise UNAUTHORIZED
    subject = decode_access_token(credentials.credentials)
    if subject is None:
        raise UNAUTHORIZED
    try:
        user_id = UUID(subject)
    except ValueError:
        raise UNAUTHORIZED
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise UNAUTHORIZED
    return user


async def limit_expensive(current_user: User = Depends(get_current_user)) -> None:
    expensive_rate_limiter.check((str(current_user.id), "expensive"))
