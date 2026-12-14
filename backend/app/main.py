import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from app.api.routes import agent, analytics, auth, cases, emails, gmail, sales_records, users, warranty_rules
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.services.legal import sync_legal_texts
from app.services.auto_sync import auto_sync_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with SessionLocal() as db:
        await sync_legal_texts(db)
    task = asyncio.create_task(auto_sync_loop()) if get_settings().auto_sync_enabled else None
    yield
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="WarrantyDesk API", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(gmail.router, prefix="/api")
app.include_router(emails.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(warranty_rules.router, prefix="/api")
app.include_router(cases.router, prefix="/api")
app.include_router(sales_records.router, prefix="/api")


@app.exception_handler(DataError)
async def invalid_data(request: Request, error: DataError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Invalid value"})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
