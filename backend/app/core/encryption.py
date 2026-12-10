from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class TokenDecryptionError(Exception):
    pass


@lru_cache
def _fernet(key: str) -> Fernet:
    return Fernet(key)


def encrypt_token(plaintext: str) -> str:
    return _fernet(get_settings().token_encryption_key).encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str) -> str:
    try:
        return _fernet(get_settings().token_encryption_key).decrypt(ciphertext.encode()).decode()
    except InvalidToken as error:
        raise TokenDecryptionError("Token cannot be decrypted") from error
