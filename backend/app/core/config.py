from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    token_encryption_key: str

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
