import pytest
from pydantic import ValidationError

from app.core.config import Settings

BASE = {
    "_env_file": None,
    "database_url": "postgresql+asyncpg://u:p@h/db",
    "jwt_secret": "s-secret-with-at-least-32-characters!",
    "token_encryption_key": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
}


def test_llm_settings_have_safe_defaults():
    settings = Settings(**BASE)
    assert settings.llm_api_key == ""
    assert settings.llm_max_concurrency == 2
    assert settings.llm_timeout_seconds == 30


def test_llm_settings_are_read_from_values():
    settings = Settings(**BASE, llm_base_url="https://x/v1", llm_api_key="k", llm_model="m", llm_max_concurrency=5)
    assert (settings.llm_base_url, settings.llm_api_key, settings.llm_model) == ("https://x/v1", "k", "m")
    assert settings.llm_max_concurrency == 5


@pytest.mark.parametrize("value", [0, -1, 21])
def test_concurrency_must_be_in_range(value):
    with pytest.raises(ValidationError):
        Settings(**BASE, llm_max_concurrency=value)


@pytest.mark.parametrize("value", [0, -5, 121])
def test_timeout_must_be_in_range(value):
    with pytest.raises(ValidationError):
        Settings(**BASE, llm_timeout_seconds=value)
