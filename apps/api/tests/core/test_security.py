from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.security import check_password, hash_password


def test_hash_is_argon2id_and_not_the_password() -> None:
    hashed = hash_password("correct horse battery staple")

    assert hashed.startswith("$argon2id$")
    assert "correct horse battery staple" not in hashed


def test_same_password_gives_different_hashes() -> None:
    # Each hash has its own random salt, so matching hashes don't reveal
    # that two advisers chose the same password.
    assert hash_password("same-password") != hash_password("same-password")


def test_correct_password_is_valid() -> None:
    result = check_password("s3cret-pass", hash_password("s3cret-pass"))

    assert result.valid is True
    assert result.new_hash is None


def test_wrong_password_is_invalid() -> None:
    assert check_password("wrong", hash_password("s3cret-pass")).valid is False


def test_passwords_are_case_sensitive() -> None:
    assert check_password("S3CRET-PASS", hash_password("s3cret-pass")).valid is False


def test_unicode_and_long_passwords_work() -> None:
    password = "pässwörd-£€-🔑-" + "x" * 200

    assert check_password(password, hash_password(password)).valid is True


def test_corrupt_stored_hash_is_invalid_not_an_error() -> None:
    assert check_password("anything", "not-a-hash").valid is False
    assert check_password("anything", "").valid is False


def test_hash_with_old_settings_is_upgraded() -> None:
    # A real Argon2 hash made with weaker settings than today's.
    old_hash = Argon2Hasher(time_cost=1, memory_cost=8192).hash("s3cret-pass")

    result = check_password("s3cret-pass", old_hash)

    assert result.valid is True
    assert result.new_hash is not None
    assert result.new_hash != old_hash
    assert check_password("s3cret-pass", result.new_hash).valid is True


def test_wrong_password_never_returns_an_upgraded_hash() -> None:
    old_hash = Argon2Hasher(time_cost=1, memory_cost=8192).hash("s3cret-pass")

    result = check_password("wrong", old_hash)

    assert result.valid is False
    assert result.new_hash is None
