"""Two-factor authentication, through the real API and test database.

Codes are generated with pyotp from the secret the API hands out, exactly as
an authenticator app would. The `clock` fixture controls the time.
"""

import re
from datetime import timedelta

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import encryption
from app.core.security import hash_password
from app.modules.identity import service
from app.modules.identity.dependencies import SESSION_COOKIE
from app.modules.identity.models import Adviser, AdviserSession, RecoveryCode
from app.scripts import reset_two_factor
from tests.conftest import Clock, use_session_token
from tests.factories import as_owner, make_adviser, make_firm

PASSWORD = "blue-kettle-river-42"
WRONG = {"detail": "That code isn't right. Please try again."}
RECOVERY_CODE_FORMAT = re.compile(r"^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$")


def make_logged_out_adviser(db: Session, email: str = "sam@example.com") -> Adviser:
    return make_adviser(
        db, make_firm(db), email=email, password_hash=hash_password(PASSWORD)
    )


def log_in(client: TestClient, email: str = "sam@example.com") -> str:
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    two_factor: str = response.json()["two_factor"]
    return two_factor


def start_setup(client: TestClient) -> str:
    """Returns the secret, as the adviser's app would receive it."""
    response = client.post("/auth/2fa/setup")
    assert response.status_code == 200
    secret: str = response.json()["secret"]
    return secret


def code(secret: str, clock: Clock, seconds_offset: int = 0) -> str:
    return pyotp.TOTP(secret).at(clock.now + timedelta(seconds=seconds_offset))


def set_up_two_factor(
    client: TestClient, db: Session, clock: Clock
) -> tuple[str, list[str]]:
    """Sign in and finish 2FA setup. Returns (secret, recovery codes)."""
    log_in(client)
    secret = start_setup(client)
    response = client.post("/auth/2fa/confirm", json={"code": code(secret, clock)})
    assert response.status_code == 200
    codes: list[str] = response.json()["recovery_codes"]
    return secret, codes


def log_out_and_back_in(client: TestClient, clock: Clock) -> None:
    client.post("/auth/logout")
    clock.advance(minutes=1)  # a fresh 30-second window for the next code
    assert log_in(client) == "code_required"


# --- Setting up ---


def test_setup_gives_a_secret_and_qr_link(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    log_in(client)

    response = client.post("/auth/2fa/setup")

    assert response.status_code == 200
    data = response.json()
    assert data["setup_uri"].startswith("otpauth://totp/Casetrack:sam%40example.com?")
    assert f"secret={data['secret']}" in data["setup_uri"]


def test_secret_is_stored_encrypted(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = make_logged_out_adviser(db)
    log_in(client)

    secret = start_setup(client)

    db.refresh(adviser)
    assert adviser.totp_secret is not None
    assert secret not in adviser.totp_secret
    assert encryption.decrypt(adviser.totp_secret) == secret


def test_setup_needs_a_password_login(client: TestClient, clock: Clock) -> None:
    assert client.post("/auth/2fa/setup").status_code == 401


def test_confirming_switches_2fa_on_and_logs_in(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = make_logged_out_adviser(db)
    log_in(client)
    secret = start_setup(client)

    response = client.post("/auth/2fa/confirm", json={"code": code(secret, clock)})

    assert response.status_code == 200
    db.refresh(adviser)
    assert adviser.totp_enabled is True
    assert client.get("/auth/me").status_code == 200


def test_confirming_gives_ten_readable_recovery_codes(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)

    _, codes = set_up_two_factor(client, db, clock)

    assert len(codes) == 10
    assert len(set(codes)) == 10
    assert all(RECOVERY_CODE_FORMAT.match(c) for c in codes)


def test_recovery_codes_are_stored_hashed(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = make_logged_out_adviser(db)

    _, codes = set_up_two_factor(client, db, clock)

    stored = db.scalars(
        select(RecoveryCode.code_hash).where(RecoveryCode.adviser_id == adviser.id)
    ).all()
    assert len(stored) == 10
    for recovery_code in codes:
        assert recovery_code not in stored
        assert recovery_code.replace("-", "") not in stored


def test_confirming_with_wrong_code_fails(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = make_logged_out_adviser(db)
    log_in(client)
    secret = start_setup(client)

    response = client.post(
        "/auth/2fa/confirm", json={"code": code(secret, clock, seconds_offset=120)}
    )

    assert response.status_code == 400
    assert response.json() == WRONG
    db.refresh(adviser)
    assert adviser.totp_enabled is False
    assert client.get("/auth/me").status_code == 401


def test_confirming_before_setup_is_refused(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    log_in(client)

    response = client.post("/auth/2fa/confirm", json={"code": "123456"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Start two-factor setup first."}


def test_setup_cannot_be_restarted_once_on(
    client: TestClient, db: Session, clock: Clock
) -> None:
    # Otherwise anyone with the password alone could replace the adviser's 2FA.
    make_logged_out_adviser(db)
    set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    response = client.post("/auth/2fa/setup")

    assert response.status_code == 409


# --- Logging in with a code ---


def test_login_with_code(client: TestClient, db: Session, clock: Clock) -> None:
    make_logged_out_adviser(db)
    secret, _ = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)
    assert client.get("/auth/me").status_code == 401  # not yet

    response = client.post("/auth/2fa/verify", json={"code": code(secret, clock)})

    assert response.status_code == 204
    assert client.get("/auth/me").status_code == 200


def test_code_from_previous_window_is_accepted(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    secret, _ = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    response = client.post(
        "/auth/2fa/verify", json={"code": code(secret, clock, seconds_offset=-30)}
    )

    assert response.status_code == 204


def test_same_code_cannot_be_used_twice(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    secret, _ = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)
    used = code(secret, clock)
    client.post("/auth/2fa/verify", json={"code": used})

    client.post("/auth/logout")
    log_in(client)  # same 30-second window
    response = client.post("/auth/2fa/verify", json={"code": used})

    assert response.status_code == 400


def test_verify_before_2fa_is_set_up_is_refused(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    log_in(client)

    response = client.post("/auth/2fa/verify", json={"code": "123456"})

    assert response.status_code == 400
    assert response.json() == {"detail": "Set up two-factor authentication first."}


def test_completing_2fa_changes_the_session_token(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    secret, _ = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)
    token_before = client.cookies[SESSION_COOKIE]

    client.post("/auth/2fa/verify", json={"code": code(secret, clock)})

    assert client.cookies[SESSION_COOKIE] != token_before
    use_session_token(client, token_before)
    assert client.get("/auth/me").status_code == 401  # the old token is dead


# --- Wrong codes ---


def test_five_wrong_codes_end_the_session(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    for _ in range(4):
        assert client.post("/auth/2fa/verify", json={"code": "000000"}).json() == WRONG
    fifth = client.post("/auth/2fa/verify", json={"code": "000000"})

    assert fifth.status_code == 401
    assert fifth.json() == {"detail": "Too many incorrect codes. Please log in again."}
    assert SESSION_COOKIE not in client.cookies
    assert client.post("/auth/2fa/verify", json={"code": "000000"}).status_code == 401


def test_four_wrong_codes_then_right_one_works(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    secret, _ = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    for _ in range(4):
        client.post("/auth/2fa/verify", json={"code": "000000"})

    response = client.post("/auth/2fa/verify", json={"code": code(secret, clock)})
    assert response.status_code == 204


def test_wrong_codes_during_setup_also_count(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    log_in(client)
    start_setup(client)

    for _ in range(4):
        client.post("/auth/2fa/confirm", json={"code": "000000"})

    assert client.post("/auth/2fa/confirm", json={"code": "000000"}).status_code == 401


def test_failed_codes_are_saved(client: TestClient, db: Session, clock: Clock) -> None:
    # Like failed passwords, the count must survive the failed request.
    adviser = make_logged_out_adviser(db)
    set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    client.post("/auth/2fa/verify", json={"code": "000000"})

    db.expire_all()
    session = db.scalars(
        select(AdviserSession).where(
            AdviserSession.adviser_id == adviser.id, AdviserSession.ended_at.is_(None)
        )
    ).one()
    assert session.failed_two_factor_count == 1


# --- Recovery codes ---


def test_recovery_code_logs_in(client: TestClient, db: Session, clock: Clock) -> None:
    make_logged_out_adviser(db)
    _, codes = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    response = client.post("/auth/2fa/recover", json={"code": codes[0]})

    assert response.status_code == 200
    assert response.json() == {"remaining_recovery_codes": 9}
    assert client.get("/auth/me").status_code == 200


def test_recovery_code_works_only_once(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    _, codes = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)
    client.post("/auth/2fa/recover", json={"code": codes[0]})
    log_out_and_back_in(client, clock)

    response = client.post("/auth/2fa/recover", json={"code": codes[0]})

    assert response.status_code == 400
    assert response.json() == WRONG


def test_recovery_code_ignores_case_spaces_and_dashes(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    _, codes = set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)
    typed = " " + codes[0].replace("-", " ").lower() + " "

    assert client.post("/auth/2fa/recover", json={"code": typed}).status_code == 200


def test_another_advisers_recovery_code_does_not_work(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db, email="sam@example.com")
    make_logged_out_adviser(db, email="jo@example.com")
    _, sams_codes = set_up_two_factor(client, db, clock)
    client.post("/auth/logout")

    log_in(client, email="jo@example.com")
    jo_secret = start_setup(client)
    client.post("/auth/2fa/confirm", json={"code": code(jo_secret, clock)})
    log_out = client.post("/auth/logout")
    assert log_out.status_code == 204
    clock.advance(minutes=1)
    log_in(client, email="jo@example.com")

    response = client.post("/auth/2fa/recover", json={"code": sams_codes[0]})

    assert response.status_code == 400


def test_wrong_recovery_codes_count_towards_the_limit(
    client: TestClient, db: Session, clock: Clock
) -> None:
    make_logged_out_adviser(db)
    set_up_two_factor(client, db, clock)
    log_out_and_back_in(client, clock)

    for _ in range(4):
        client.post("/auth/2fa/recover", json={"code": "AAAA-AAAA-AAAA-AAAA"})

    response = client.post("/auth/2fa/recover", json={"code": "AAAA-AAAA-AAAA-AAAA"})
    assert response.status_code == 401


# --- Admin reset for a lost phone ---


def test_reset_clears_2fa_and_logs_out_everywhere(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = make_logged_out_adviser(db)
    set_up_two_factor(client, db, clock)
    assert client.get("/auth/me").status_code == 200

    # Forget what this test session loaded earlier: the requests above changed
    # the adviser, and a real script run starts with a fresh session.
    db.expire_all()
    service.reset_two_factor(db, email="SAM@example.com", now=clock.now)

    db.refresh(adviser)
    assert adviser.totp_enabled is False
    assert adviser.totp_secret is None
    with as_owner(db):
        assert (
            db.scalars(
                select(RecoveryCode).where(RecoveryCode.adviser_id == adviser.id)
            ).all()
            == []
        )
    assert client.get("/auth/me").status_code == 401
    # At the next login they're asked to set 2FA up again.
    clock.advance(minutes=1)
    assert log_in(client) == "setup_required"


def test_reset_script(
    db: Session,
    session_factory: object,
    capsys: pytest.CaptureFixture[str],
) -> None:
    adviser = make_logged_out_adviser(db)
    adviser.totp_enabled = True
    db.flush()

    exit_code = reset_two_factor.main(["sam@example.com"], session_factory)  # type: ignore[arg-type]

    assert exit_code == 0
    output = capsys.readouterr().out
    assert str(adviser.id) in output
    assert "sam@example.com" not in output  # IDs only, never personal details
    db.refresh(adviser)
    assert adviser.totp_enabled is False


def test_reset_script_unknown_email(
    session_factory: object, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = reset_two_factor.main(["nobody@example.com"], session_factory)  # type: ignore[arg-type]

    assert exit_code == 1
    assert "No adviser with that email" in capsys.readouterr().out
