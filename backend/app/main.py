from fastapi import FastAPI

from app.api.routes import agent, analytics, auth, emails, followups, gmail, tasks, users

app = FastAPI(title="AI MailMate API")

app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(gmail.router, prefix="/api")
app.include_router(emails.router, prefix="/api")
app.include_router(followups.router, prefix="/api")
app.include_router(tasks.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
