from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)


def test_hash_password_does_not_store_plain_text():
    hashed = hash_password("correct-horse")

    assert hashed != "correct-horse"
    assert hashed.startswith("$argon2")


def test_hash_password_uses_random_salt():
    assert hash_password("same-password") != hash_password("same-password")


def test_verify_password_accepts_correct_password():
    hashed = hash_password("correct-horse")

    assert verify_password("correct-horse", hashed) is True


def test_verify_password_rejects_wrong_password():
    hashed = hash_password("correct-horse")

    assert verify_password("wrong-password", hashed) is False


def test_verify_password_returns_false_for_malformed_hash():
    assert verify_password("anything", "not-a-valid-hash") is False


def test_access_token_roundtrip_returns_subject():
    token = create_access_token("user-123")

    assert decode_access_token(token) == "user-123"


def test_expired_access_token_is_rejected():
    token = create_access_token("user-123", expires_delta=timedelta(seconds=-1))

    assert decode_access_token(token) is None


def test_access_token_signed_with_other_secret_is_rejected():
    settings = get_settings()
    forged = jwt.encode(
        {"sub": "user-123", "type": "access", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        "another-secret-key-with-at-least-32-bytes",
        algorithm=settings.jwt_algorithm,
    )

    assert decode_access_token(forged) is None


def test_token_with_wrong_type_is_rejected():
    settings = get_settings()
    token = jwt.encode(
        {"sub": "user-123", "type": "refresh", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )

    assert decode_access_token(token) is None


def test_malformed_token_is_rejected():
    assert decode_access_token("not-a-jwt") is None


def test_generate_refresh_token_returns_token_and_its_hash():
    token, token_hash = generate_refresh_token()

    assert token != token_hash
    assert token_hash == hash_refresh_token(token)
    assert len(token_hash) == 64


def test_generate_refresh_token_is_unique():
    first, _ = generate_refresh_token()
    second, _ = generate_refresh_token()

    assert first != second


def test_hash_refresh_token_is_deterministic():
    assert hash_refresh_token("abc") == hash_refresh_token("abc")
    assert hash_refresh_token("abc") != hash_refresh_token("abd")
