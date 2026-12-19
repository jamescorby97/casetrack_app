import pytest

from app.core.passwords import MAX_LENGTH, MIN_LENGTH, password_problem


def test_good_password_has_no_problem() -> None:
    assert password_problem("blue-kettle-river-42") is None


def test_passphrase_with_spaces_is_allowed() -> None:
    assert password_problem("three random words here") is None


def test_no_symbols_or_capitals_required() -> None:
    assert password_problem("lowercaseonlywords") is None


@pytest.mark.parametrize(
    ("length", "allowed"),
    [
        (MIN_LENGTH - 1, False),
        (MIN_LENGTH, True),
        (MAX_LENGTH, True),
        (MAX_LENGTH + 1, False),
    ],
)
def test_length_limits(length: int, allowed: bool) -> None:
    # "kz" repeated: not a common password, so only length matters.
    password = ("kz" * MAX_LENGTH)[:length]

    assert (password_problem(password) is None) is allowed


def test_too_short_message() -> None:
    assert password_problem("short") == "Password must be at least 12 characters."


@pytest.mark.parametrize(
    "password",
    ["qwerty123456", "QWERTY123456", "1q2w3e4r5t6y", " qwerty123456 "],
)
def test_common_passwords_are_rejected_ignoring_case(password: str) -> None:
    assert password_problem(password) == (
        "This password is too common. Please choose a different one."
    )
