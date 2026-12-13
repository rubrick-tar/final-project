from uuid import UUID
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models import ConnectedAccount, User
from app.schemas.gmail import AccountSettings, AuthorizeUrl, ConnectedAccountRead
from app.services import gmail as gmail_service

router = APIRouter(prefix="/gmail", tags=["gmail"])


@router.get("/connect", response_model=AuthorizeUrl)
async def connect(current_user: User = Depends(get_current_user)):
    if not get_settings().google_client_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google OAuth is not configured")
    state = gmail_service.create_state(current_user.id)
    return AuthorizeUrl(authorize_url=gmail_service.build_authorize_url(state))


@router.get("/callback", include_in_schema=False)
async def callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    target = f"{get_settings().frontend_url}/settings"
    user_id = gmail_service.parse_state(state) if state else None
    if error or not code or user_id is None:
        return RedirectResponse(f"{target}?{urlencode({'gmail': 'error'})}")
    try:
        await gmail_service.connect_account(db, user_id, code)
    except gmail_service.GmailOAuthError:
        return RedirectResponse(f"{target}?{urlencode({'gmail': 'error'})}")
    return RedirectResponse(f"{target}?{urlencode({'gmail': 'connected'})}")


@router.get("/accounts", response_model=list[ConnectedAccountRead])
async def list_accounts(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await gmail_service.list_accounts(db, current_user.id)


@router.patch("/accounts/{account_id}", response_model=ConnectedAccountRead)
async def update_account_settings(
    account_id: UUID,
    body: AccountSettings,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    account = await db.scalar(
        select(ConnectedAccount).where(ConnectedAccount.id == account_id, ConnectedAccount.user_id == current_user.id)
    )
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    account.sync_schedule = body.sync_schedule
    account.auto_scan = body.auto_scan
    account.sync_error = None
    await db.commit()
    await db.refresh(account)
    return account


@router.delete("/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not await gmail_service.disconnect_account(db, current_user.id, account_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
