from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models import SaleRecord, User
from app.schemas.imports import CsvImportRequest, CsvImportResult, RowErrorRead
from app.schemas.sales import SaleRecordPage
from app.services.csv_import import CsvError
from app.services.sales import TooManyRecords, import_sales

router = APIRouter(prefix="/sales-records", tags=["sales"])


@router.get("", response_model=SaleRecordPage)
async def list_records(
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(SaleRecord).where(SaleRecord.user_id == current_user.id)
    if q and q.strip():
        pattern = q.strip()
        query = query.where(
            or_(
                SaleRecord.serial_number.icontains(pattern, autoescape=True),
                SaleRecord.product.icontains(pattern, autoescape=True),
                SaleRecord.order_number.icontains(pattern, autoescape=True),
            )
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    items = (await db.execute(query.order_by(SaleRecord.sold_on.desc(), SaleRecord.id).limit(limit).offset(offset))).scalars()
    return SaleRecordPage(items=list(items), total=total)


@router.post("/import", response_model=CsvImportResult)
async def import_records(
    body: CsvImportRequest, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    today = datetime.now(timezone.utc).date()
    try:
        created, updated, errors = await import_sales(db, current_user.id, body.content, today, body.dry_run)
    except CsvError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from None
    except TooManyRecords:
        raise HTTPException(status.HTTP_409_CONFLICT, "Too many sales records") from None
    return CsvImportResult(
        created=created,
        updated=updated,
        errors=[RowErrorRead(row=error.row, message=error.message) for error in errors],
        dry_run=body.dry_run,
    )


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_record(
    record_id: UUID, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    record = await db.scalar(select(SaleRecord).where(SaleRecord.id == record_id, SaleRecord.user_id == current_user.id))
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Record not found")
    await db.delete(record)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
