import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.encryption import TokenDecryptionError, decrypt_token, encrypt_token


def test_round_trip_returns_original_token():
    assert decrypt_token(encrypt_token("ya29.access-token")) == "ya29.access-token"


def test_round_trip_supports_unicode():
    assert decrypt_token(encrypt_token("токен-🔑")) == "токен-🔑"


def test_ciphertext_does_not_contain_plaintext():
    assert "ya29.access-token" not in encrypt_token("ya29.access-token")


def test_same_token_encrypts_to_different_ciphertexts():
    assert encrypt_token("same") != encrypt_token("same")


def test_garbage_ciphertext_is_rejected():
    with pytest.raises(TokenDecryptionError):
        decrypt_token("not-a-fernet-token")


def test_tampered_ciphertext_is_rejected():
    ciphertext = encrypt_token("secret")
    tampered = ciphertext[:-4] + ("AAAA" if not ciphertext.endswith("AAAA") else "BBBB")
    with pytest.raises(TokenDecryptionError):
        decrypt_token(tampered)


def test_ciphertext_from_another_key_is_rejected(monkeypatch):
    ciphertext = encrypt_token("secret")
    get_settings.cache_clear()
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", Fernet.generate_key().decode())
    try:
        with pytest.raises(TokenDecryptionError):
            decrypt_token(ciphertext)
    finally:
        get_settings.cache_clear()


def test_settings_accept_valid_key():
    key = Fernet.generate_key().decode()
    settings = Settings(
        _env_file=None, database_url="postgresql+asyncpg://u:p@h/db", jwt_secret="s", token_encryption_key=key
    )
    assert settings.token_encryption_key == key


@pytest.mark.parametrize("key", ["", "bad", "MDEy"])
def test_settings_reject_invalid_key(key):
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None, database_url="postgresql+asyncpg://u:p@h/db", jwt_secret="s", token_encryption_key=key
        )
