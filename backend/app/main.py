from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from app.api.routes import agent, analytics, auth, cases, emails, followups, gmail, tasks, users, warranty_rules

app = FastAPI(title="AI MailMate API")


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
app.include_router(followups.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(warranty_rules.router, prefix="/api")
app.include_router(cases.router, prefix="/api")


@app.exception_handler(DataError)
async def invalid_data(request: Request, error: DataError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "Invalid value"})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
