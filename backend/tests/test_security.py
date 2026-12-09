from app.core.security import hash_password, verify_password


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
