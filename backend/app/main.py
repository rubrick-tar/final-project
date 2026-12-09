from fastapi import FastAPI

from app.api.routes import auth

app = FastAPI(title="AI MailMate API")

app.include_router(auth.router, prefix="/api")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
