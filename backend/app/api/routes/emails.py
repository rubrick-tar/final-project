from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, limit_expensive
from app.database.session import get_db
from app.llm.client import get_llm_provider
from app.llm.provider import (
    LLMError,
    LLMNotConfiguredError,
    LLMProvider,
    LLMRateLimitError,
    LLMStepLimitError,
    LLMUnavailableError,
)
from app.models import ConnectedAccount, Email, EmailCategory, User
from app.schemas.task import TaskSuggestions
from app.schemas.email import ClassificationRead, ClassifyBatchResult, DraftRead, DraftRequest, EmailPage, EmailRead, ReplyRead, ReplyRequest, SendRead, SendRequest, SpamUpdate, SummaryRead, SyncResult
from app.services import email_classification
from app.services.cases import case_context
from app.services.email_reply import generate_reply, reply_subject
from app.services.email_summary import summarize_email
from app.services.task_extraction import extract_tasks
from app.services.email_classification import Category, Classification, Priority
from app.services import gmail as gmail_service
from app.services.email_sync import sync_emails
from app.services.gmail_provider import GmailProvider
from app.services.mail_provider import MailProvider, MailProviderError

router = APIRouter(prefix="/emails", tags=["emails"])


def llm_http_error(error: LLMError) -> HTTPException:
    if isinstance(error, LLMNotConfiguredError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "LLM is not configured")
    if isinstance(error, LLMRateLimitError):
        return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "LLM rate limit reached, try again later")
    if isinstance(error, LLMStepLimitError):
        return HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "This request needs too many steps. Ask for less at once, for example one email at a time.",
        )
    if isinstance(error, LLMUnavailableError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "LLM is unavailable, try again later")
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "LLM returned an invalid response")


def to_read(email: Email, record: EmailCategory | None) -> EmailRead:
    item = EmailRead.model_validate(email)
    if record is not None:
        item.category = record.category
        item.priority = record.priority
    return item


async def get_owned_email(db: AsyncSession, email_id: UUID, user: User) -> Email:
    result = await db.execute(select(Email).where(Email.id == email_id, Email.user_id == user.id))
    email = result.scalar_one_or_none()
    if email is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Email not found")
    return email


async def get_provider(db: AsyncSession, account: ConnectedAccount) -> MailProvider:
    return GmailProvider(await gmail_service.get_valid_access_token(db, account))


@router.post("/sync", response_model=SyncResult, dependencies=[Depends(limit_expensive)])
async def sync(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    created = 0
    try:
        for account in await gmail_service.list_accounts(db, current_user.id):
            created += await sync_emails(db, account, await get_provider(db, account))
    except (gmail_service.GmailOAuthError, MailProviderError) as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Mail provider request failed") from error
    return SyncResult(created=created)


@router.get("", response_model=EmailPage)
async def list_emails(
    q: str | None = Query(None, max_length=200),
    is_read: bool | None = None,
    has_attachments: bool | None = None,
    account_id: UUID | None = None,
    spam: Literal["only"] | None = None,
    sender: str | None = Query(None, max_length=200),
    category: Category | Literal["unclassified"] | None = None,
    priority: Priority | None = None,
    received_from: date | None = None,
    received_to: date | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1_000_000),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Email.user_id == current_user.id, Email.is_spam.is_(spam == "only")]
    if q:
        conditions.append(
            or_(
                Email.subject.icontains(q, autoescape=True),
                Email.sender.icontains(q, autoescape=True),
                Email.snippet.icontains(q, autoescape=True),
            )
        )
    if is_read is not None:
        conditions.append(Email.is_read == is_read)
    if has_attachments is not None:
        conditions.append(Email.has_attachments == has_attachments)
    if account_id is not None:
        conditions.append(Email.connected_account_id == account_id)
    if sender:
        conditions.append(Email.sender.icontains(sender, autoescape=True))
    if category == "unclassified":
        conditions.append(EmailCategory.id.is_(None))
    elif category:
        conditions.append(EmailCategory.category == category)
    if priority:
        conditions.append(EmailCategory.priority == priority)
    if received_from:
        conditions.append(Email.received_at >= datetime.combine(received_from, time(), tzinfo=timezone.utc))
    if received_to:
        conditions.append(Email.received_at < datetime.combine(received_to + timedelta(days=1), time(), tzinfo=timezone.utc))

    total = await db.scalar(
        select(func.count())
        .select_from(Email)
        .outerjoin(EmailCategory, EmailCategory.email_id == Email.id)
        .where(*conditions)
    )
    result = await db.execute(
        select(Email, EmailCategory)
        .outerjoin(EmailCategory, EmailCategory.email_id == Email.id)
        .where(*conditions)
        .order_by(Email.received_at.desc(), Email.id)
        .limit(limit)
        .offset(offset)
    )
    items = [to_read(email, record) for email, record in result.all()]
    return EmailPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{email_id}", response_model=EmailRead)
async def read_email(email_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    email = await get_owned_email(db, email_id, current_user)
    return to_read(email, await email_classification.get_classification(db, email))


@router.post("/classify-batch", response_model=ClassifyBatchResult, dependencies=[Depends(limit_expensive)])
async def classify_batch(
    limit: int = Query(20, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    try:
        return await email_classification.classify_unclassified(db, current_user.id, llm, limit)
    except LLMError as error:
        raise llm_http_error(error) from error


@router.post("/{email_id}/classify", response_model=ClassificationRead, dependencies=[Depends(limit_expensive)])
async def classify(
    email_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    email = await get_owned_email(db, email_id, current_user)
    try:
        return await email_classification.classify_email(db, email, llm)
    except LLMError as error:
        raise llm_http_error(error) from error


@router.patch("/{email_id}/spam", response_model=EmailRead)
async def update_spam(
    email_id: UUID,
    body: SpamUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    email = await get_owned_email(db, email_id, current_user)
    email.is_spam = body.is_spam
    await db.commit()
    await db.refresh(email)
    return to_read(email, await email_classification.get_classification(db, email))


@router.put("/{email_id}/classification", response_model=ClassificationRead)
async def update_classification(
    email_id: UUID,
    body: Classification,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    email = await get_owned_email(db, email_id, current_user)
    return await email_classification.set_manual_classification(db, email, body)


@router.post("/{email_id}/summary", response_model=SummaryRead, dependencies=[Depends(limit_expensive)])
async def summarize(
    email_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    email = await get_owned_email(db, email_id, current_user)
    try:
        return SummaryRead(summary=await summarize_email(db, email, llm))
    except LLMError as error:
        raise llm_http_error(error) from error


@router.post("/{email_id}/extract-tasks", response_model=TaskSuggestions, dependencies=[Depends(limit_expensive)])
async def extract_email_tasks(
    email_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    email = await get_owned_email(db, email_id, current_user)
    try:
        return TaskSuggestions(suggestions=await extract_tasks(email, llm))
    except LLMError as error:
        raise llm_http_error(error) from error


@router.post("/{email_id}/reply", response_model=ReplyRead, dependencies=[Depends(limit_expensive)])
async def reply(
    email_id: UUID,
    body: ReplyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    email = await get_owned_email(db, email_id, current_user)
    try:
        return ReplyRead(reply=await generate_reply(email, body.style, llm, await case_context(db, email)))
    except LLMError as error:
        raise llm_http_error(error) from error


@router.post("/{email_id}/draft", response_model=DraftRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(limit_expensive)])
async def create_draft(
    email_id: UUID,
    body: DraftRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    email = await get_owned_email(db, email_id, current_user)
    return DraftRead(draft_id=await reply_via_provider(db, email, body.body, send=False, subject=body.subject))


@router.post("/{email_id}/send", response_model=SendRead, dependencies=[Depends(limit_expensive)])
async def send_reply(
    email_id: UUID,
    body: SendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    email = await get_owned_email(db, email_id, current_user)
    return SendRead(message_id=await reply_via_provider(db, email, body.body, send=True, subject=body.subject))


async def reply_via_provider(
    db: AsyncSession, email: Email, text: str, send: bool, subject: str | None = None
) -> str:
    if email.is_spam:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cannot reply to a spam email")
    account = await db.get(ConnectedAccount, email.connected_account_id)
    try:
        provider = await get_provider(db, account)
        recipient = await provider.reply_recipient(email.provider_message_id, account.email_address)
        action = provider.send_message if send else provider.create_draft
        return await action(recipient or email.sender, subject or reply_subject(email.subject), text, email.thread_id)
    except (gmail_service.GmailOAuthError, MailProviderError) as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Mail provider request failed") from error
