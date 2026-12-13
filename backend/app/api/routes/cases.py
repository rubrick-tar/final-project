from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, limit_expensive
from app.api.routes.emails import llm_http_error
from app.database.session import get_db
from app.llm.client import get_llm_provider
from app.llm.provider import LLMError, LLMProvider
from app.models import CaseEmail, Email, RmaCase, User
from app.schemas.case import CaseDetail, CasePage, CaseRead, CaseStats, CaseStatusUpdate, CaseUpdate, ScanResult
from app.services.case_extraction import CASE_TYPES
from app.services.cases import STATUSES, apply_warranty, scan_emails

router = APIRouter(prefix="/cases", tags=["cases"])

ATTENTION_STATUSES = ("New", "Under Review")


async def get_owned_case(db: AsyncSession, case_id: UUID, user: User) -> RmaCase:
    case = await db.scalar(select(RmaCase).where(RmaCase.id == case_id, RmaCase.user_id == user.id))
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case


async def counts(db: AsyncSession, user: User, column) -> dict[str, int]:
    rows = await db.execute(
        select(column, func.count()).where(RmaCase.user_id == user.id, column.is_not(None)).group_by(column)
    )
    return {key: total for key, total in rows}


@router.get("", response_model=CasePage)
async def list_cases(
    q: str | None = Query(None, max_length=100),
    case_type: str | None = Query(None, max_length=32),
    case_status: str | None = Query(None, alias="status", max_length=32),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(RmaCase).where(RmaCase.user_id == current_user.id)
    if case_type:
        query = query.where(RmaCase.case_type == case_type)
    if case_status:
        query = query.where(RmaCase.status == case_status)
    term = (q or "").strip().lstrip("#")
    if term:
        matches = [
            RmaCase.customer_name.icontains(term, autoescape=True),
            RmaCase.product_name.icontains(term, autoescape=True),
            RmaCase.product_model.icontains(term, autoescape=True),
        ]
        if term.isdigit() and len(term) < 10:
            matches.append(RmaCase.number == int(term))
        query = query.where(or_(*matches))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    page = await db.execute(query.order_by(RmaCase.updated_at.desc(), RmaCase.id).limit(limit).offset(offset))
    return CasePage(items=page.scalars().all(), total=total)


@router.get("/stats", response_model=CaseStats)
async def case_stats(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    by_status = await counts(db, current_user, RmaCase.status)
    return CaseStats(
        total=sum(by_status.values()),
        by_status={name: by_status.get(name, 0) for name in STATUSES},
        by_type={name: v for name, v in (await counts(db, current_user, RmaCase.case_type)).items() if name in CASE_TYPES},
        by_warranty=await counts(db, current_user, RmaCase.warranty_status),
        needs_attention=sum(by_status.get(name, 0) for name in ATTENTION_STATUSES),
    )


@router.post("/scan", response_model=ScanResult, dependencies=[Depends(limit_expensive)])
async def scan(
    limit: int = Query(10, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMProvider = Depends(get_llm_provider),
):
    try:
        return await scan_emails(db, current_user.id, llm, limit)
    except LLMError as error:
        raise llm_http_error(error) from error


@router.get("/{case_id}", response_model=CaseDetail)
async def get_case(case_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    case = await get_owned_case(db, case_id, current_user)
    rows = await db.execute(
        select(Email)
        .join(CaseEmail, CaseEmail.email_id == Email.id)
        .where(CaseEmail.case_id == case.id, Email.user_id == current_user.id)
        .order_by(Email.received_at, Email.id)
    )
    detail = CaseDetail.model_validate(
        {
            **CaseRead.model_validate(case).model_dump(),
            "warranty_reasons": case.warranty_reasons or [],
            "missing_info": case.missing_info or [],
            "emails": rows.scalars().all(),
        },
        from_attributes=True,
    )
    return detail


@router.patch("/{case_id}", response_model=CaseRead)
async def update_case(
    case_id: UUID,
    body: CaseUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await get_owned_case(db, case_id, current_user)
    for name, value in body.model_dump(exclude_unset=True).items():
        if name != "proof_of_purchase" or value is not None:
            setattr(case, name, value)
    await apply_warranty(db, case, datetime.now(timezone.utc).date())
    await db.commit()
    await db.refresh(case)
    return case


@router.patch("/{case_id}/status", response_model=CaseRead)
async def update_status(
    case_id: UUID,
    body: CaseStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    case = await get_owned_case(db, case_id, current_user)
    case.status = body.status
    await db.commit()
    await db.refresh(case)
    return case
