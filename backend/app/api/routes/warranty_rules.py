from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import User, WarrantyRule
from app.schemas.imports import CsvImportRequest, CsvImportResult, RowErrorRead
from app.schemas.warranty import WarrantyRuleCreate, WarrantyRuleRead
from app.services.csv_import import CsvError
from app.services.rules_import import MAX_RULES, TooManyRules, import_rules

router = APIRouter(prefix="/warranty-rules", tags=["warranty"])


@router.get("", response_model=list[WarrantyRuleRead])
async def list_rules(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WarrantyRule).where(WarrantyRule.user_id == current_user.id).order_by(WarrantyRule.product)
    )
    return result.scalars().all()


@router.post("", response_model=WarrantyRuleRead, status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: WarrantyRuleCreate, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    existing = await db.scalar(select(func.count()).select_from(WarrantyRule).where(WarrantyRule.user_id == current_user.id))
    if existing >= MAX_RULES:
        raise HTTPException(status.HTTP_409_CONFLICT, "Too many warranty rules")
    duplicate = await db.scalar(
        select(WarrantyRule.id).where(
            WarrantyRule.user_id == current_user.id, func.lower(WarrantyRule.product) == body.product.lower()
        )
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "A rule for this product already exists")
    rule = WarrantyRule(user_id=current_user.id, product=body.product, months=body.months)
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return rule


@router.post("/import", response_model=CsvImportResult)
async def import_rules_csv(
    body: CsvImportRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    try:
        created, updated, errors = await import_rules(db, current_user.id, body.content, body.dry_run)
    except CsvError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from None
    except TooManyRules:
        raise HTTPException(status.HTTP_409_CONFLICT, "Too many warranty rules") from None
    return CsvImportResult(
        created=created,
        updated=updated,
        errors=[RowErrorRead(row=error.row, message=error.message) for error in errors],
        dry_run=body.dry_run,
    )


@router.put("/{rule_id}", response_model=WarrantyRuleRead)
async def update_rule(
    rule_id: UUID,
    body: WarrantyRuleCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rule = await db.scalar(
        select(WarrantyRule).where(WarrantyRule.id == rule_id, WarrantyRule.user_id == current_user.id)
    )
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rule not found")
    duplicate = await db.scalar(
        select(WarrantyRule.id).where(
            WarrantyRule.user_id == current_user.id,
            WarrantyRule.id != rule_id,
            func.lower(WarrantyRule.product) == body.product.lower(),
        )
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "A rule for this product already exists")
    rule.product = body.product
    rule.months = body.months
    await db.commit()
    await db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(rule_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rule = await db.scalar(
        select(WarrantyRule).where(WarrantyRule.id == rule_id, WarrantyRule.user_id == current_user.id)
    )
    if rule is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rule not found")
    await db.delete(rule)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
