import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.encryption import decrypt_token, encrypt_token
from app.models import ConnectedAccount

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPES = [
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]
STATE_TYPE = "gmail_oauth_state"
REFRESH_MARGIN = timedelta(seconds=60)
TIMEOUT = 10.0


class GmailOAuthError(Exception):
    pass


def create_state(user_id: uuid.UUID) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": STATE_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.oauth_state_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def parse_state(state: str) -> uuid.UUID | None:
    settings = get_settings()
    try:
        payload = jwt.decode(state, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != STATE_TYPE:
            return None
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def build_authorize_url(state: str) -> str:
    settings = get_settings()
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def _post_token(data: dict[str, str]) -> dict:
    settings = get_settings()
    payload = {"client_id": settings.google_client_id, "client_secret": settings.google_client_secret, **data}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(TOKEN_URL, data=payload)
    except httpx.HTTPError as error:
        raise GmailOAuthError("Google token endpoint is unreachable") from error
    if response.status_code != 200:
        raise GmailOAuthError("Google rejected the token request")
    return response.json()


async def _fetch_email(access_token: str) -> str:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError as error:
        raise GmailOAuthError("Google userinfo endpoint is unreachable") from error
    email = response.json().get("email") if response.status_code == 200 else None
    if not email:
        raise GmailOAuthError("Cannot read the Google account email")
    return email


def _expires_at(tokens: dict) -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=int(tokens.get("expires_in", 3600)))


async def connect_account(db: AsyncSession, user_id: uuid.UUID, code: str) -> ConnectedAccount:
    settings = get_settings()
    tokens = await _post_token(
        {"code": code, "grant_type": "authorization_code", "redirect_uri": settings.google_redirect_uri}
    )
    access_token = tokens.get("access_token")
    if not access_token:
        raise GmailOAuthError("Google did not return an access token")
    email = await _fetch_email(access_token)

    result = await db.execute(
        select(ConnectedAccount).where(
            ConnectedAccount.user_id == user_id,
            ConnectedAccount.provider == "gmail",
            ConnectedAccount.email_address == email,
        )
    )
    account = result.scalar_one_or_none()
    if account is None:
        account = ConnectedAccount(user_id=user_id, provider="gmail", email_address=email)
        db.add(account)
    account.encrypted_access_token = encrypt_token(access_token)
    if tokens.get("refresh_token"):
        account.encrypted_refresh_token = encrypt_token(tokens["refresh_token"])
    account.token_expires_at = _expires_at(tokens)
    account.scopes = tokens.get("scope")
    await db.commit()
    await db.refresh(account)
    return account


async def get_valid_access_token(db: AsyncSession, account: ConnectedAccount) -> str:
    expires_at = account.token_expires_at
    if expires_at is None or expires_at - REFRESH_MARGIN <= datetime.now(timezone.utc):
        if not account.encrypted_refresh_token:
            raise GmailOAuthError("Access token expired and no refresh token is stored")
        tokens = await _post_token(
            {"refresh_token": decrypt_token(account.encrypted_refresh_token), "grant_type": "refresh_token"}
        )
        if not tokens.get("access_token"):
            raise GmailOAuthError("Google did not return an access token")
        account.encrypted_access_token = encrypt_token(tokens["access_token"])
        account.token_expires_at = _expires_at(tokens)
        await db.commit()
    return decrypt_token(account.encrypted_access_token)


async def list_accounts(db: AsyncSession, user_id: uuid.UUID) -> list[ConnectedAccount]:
    result = await db.execute(
        select(ConnectedAccount).where(ConnectedAccount.user_id == user_id).order_by(ConnectedAccount.created_at)
    )
    return list(result.scalars())


async def disconnect_account(db: AsyncSession, user_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    result = await db.execute(
        select(ConnectedAccount).where(ConnectedAccount.id == account_id, ConnectedAccount.user_id == user_id)
    )
    account = result.scalar_one_or_none()
    if account is None:
        return False
    token = account.encrypted_refresh_token or account.encrypted_access_token
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            await client.post(REVOKE_URL, data={"token": decrypt_token(token)})
    except httpx.HTTPError:
        pass
    await db.delete(account)
    await db.commit()
    return True
