import pytest
from cryptography.fernet import InvalidToken

from app.core.encryption import decrypt, encrypt


def test_round_trip() -> None:
    assert decrypt(encrypt("JBSWY3DPEHPK3PXP")) == "JBSWY3DPEHPK3PXP"


def test_encrypted_value_does_not_contain_the_original() -> None:
    assert "JBSWY3DPEHPK3PXP" not in encrypt("JBSWY3DPEHPK3PXP")


def test_same_value_encrypts_differently_each_time() -> None:
    assert encrypt("same") != encrypt("same")


def test_tampered_value_is_rejected() -> None:
    encrypted = encrypt("JBSWY3DPEHPK3PXP")
    tampered = encrypted[:-5] + ("A" if encrypted[-5] != "A" else "B") + encrypted[-4:]

    with pytest.raises(InvalidToken):
        decrypt(tampered)
