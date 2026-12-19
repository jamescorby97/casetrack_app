from app.modules.identity.service import (
    INVITE_CODE_ALPHABET,
    INVITE_CODE_LENGTH,
    generate_invite_code,
    normalise_invite_code,
)


def test_invite_code_length_and_characters() -> None:
    code = generate_invite_code()

    assert len(code) == INVITE_CODE_LENGTH
    assert set(code) <= set(INVITE_CODE_ALPHABET)


def test_alphabet_has_no_look_alike_characters() -> None:
    assert not set("0O1IL") & set(INVITE_CODE_ALPHABET)


def test_invite_codes_are_random() -> None:
    codes = {generate_invite_code() for _ in range(1000)}

    assert len(codes) == 1000


def test_normalise_ignores_case_spaces_and_dashes() -> None:
    assert normalise_invite_code(" abcd-efgh jkmn ") == "ABCDEFGHJKMN"
