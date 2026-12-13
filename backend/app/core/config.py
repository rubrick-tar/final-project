from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    token_encryption_key: str
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/gmail/callback"
    frontend_url: str = "http://localhost:5173"
    oauth_state_expire_minutes: int = 10
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_max_concurrency: int = Field(default=2, ge=1, le=20)
    llm_timeout_seconds: float = Field(default=30, gt=0, le=120)
    auto_sync_enabled: bool = True
    auto_sync_timezone: str = "Europe/Kyiv"
    auto_sync_tick_seconds: int = Field(default=600, ge=30, le=3600)

    @field_validator("jwt_secret")
    @classmethod
    def secret_must_be_long_enough(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    @field_validator("token_encryption_key")
    @classmethod
    def key_must_be_valid_fernet_key(cls, value: str) -> str:
        try:
            Fernet(value)
        except ValueError as error:
            raise ValueError("TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from error
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
