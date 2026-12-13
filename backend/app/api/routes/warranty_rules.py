from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import User, WarrantyRule
from app.schemas.warranty import WarrantyRuleCreate, WarrantyRuleRead

router = APIRouter(prefix="/warranty-rules", tags=["warranty"])

MAX_RULES = 200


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
