import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginRequest, RegisterRequest, TokenPair


def test_register_request_normalizes_email_to_lowercase():
    data = RegisterRequest(email="User@Example.COM", password="LongEnough123")

    assert data.email == "user@example.com"


@pytest.mark.parametrize(
    "password",
    [
        "Short1a",
        "alllowercase123",
        "ALLUPPERCASE123",
        "NoDigitsHereAtAll",
    ],
)
def test_register_request_rejects_weak_password(password):
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password=password)


def test_register_request_rejects_too_long_password():
    with pytest.raises(ValidationError):
        RegisterRequest(email="user@example.com", password="Aa1" * 50)


def test_register_request_accepts_strong_password_without_special_chars():
    data = RegisterRequest(email="user@example.com", password="LongEnough123")

    assert data.password == "LongEnough123"


def test_register_request_rejects_invalid_email():
    with pytest.raises(ValidationError):
        RegisterRequest(email="not-an-email", password="LongEnough123")


def test_login_request_normalizes_email_to_lowercase():
    data = LoginRequest(email="User@Example.COM", password="x")

    assert data.email == "user@example.com"


def test_token_pair_defaults_to_bearer():
    pair = TokenPair(access_token="a", refresh_token="r")

    assert pair.token_type == "bearer"
