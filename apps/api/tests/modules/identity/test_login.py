"""Login, sessions and logout, through the real API and test database.

The `clock` fixture fixes the app's "now", so tests can jump forward 30
minutes or 12 hours without waiting or mocking.
"""

import hashlib

import httpx2
from fastapi.testclient import TestClient
from pwdlib.hashers.argon2 import Argon2Hasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import check_password, hash_password
from app.modules.identity.dependencies import SESSION_COOKIE
from app.modules.identity.models import Adviser, AdviserSession
from tests.conftest import Clock, use_session_token
from tests.factories import as_owner, make_adviser, make_firm

PASSWORD = "blue-kettle-river-42"
FAILED = {"detail": "Email or password is incorrect."}


def adviser_with_password(db: Session, email: str = "sam@example.com") -> Adviser:
    return make_adviser(
        db, make_firm(db), email=email, password_hash=hash_password(PASSWORD)
    )


def log_in(
    client: TestClient, email: str = "sam@example.com", password: str = PASSWORD
) -> httpx2.Response:
    return client.post("/auth/login", json={"email": email, "password": password})


def sessions_for(db: Session, adviser: Adviser) -> list[AdviserSession]:
    """All the adviser's sessions, checked as the owner so none can hide."""
    db.expire_all()  # see what the requests wrote, not cached objects
    with as_owner(db):
        return list(
            db.scalars(
                select(AdviserSession).where(AdviserSession.adviser_id == adviser.id)
            )
        )


def complete_two_factor(db: Session, adviser: Adviser, clock: Clock) -> None:
    # Stand-in for step 5 (2FA), which will do this through the API.
    for session in sessions_for(db, adviser):
        session.two_factor_completed_at = clock.now
    db.flush()


def fully_logged_in(client: TestClient, db: Session, clock: Clock) -> Adviser:
    adviser = adviser_with_password(db)
    assert log_in(client).status_code == 200
    complete_two_factor(db, adviser, clock)
    return adviser


# --- Logging in ---


def test_login_succeeds_and_asks_for_2fa_setup(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)

    response = log_in(client)

    assert response.status_code == 200
    assert response.json() == {
        "adviser_id": str(adviser.id),
        "full_name": adviser.full_name,
        "two_factor": "setup_required",
    }


def test_login_asks_for_code_when_2fa_already_set_up(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)
    adviser.totp_enabled = True
    db.flush()

    assert log_in(client).json()["two_factor"] == "code_required"


def test_session_cookie_is_secure(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)

    cookie = log_in(client).headers["set-cookie"]

    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=lax" in cookie
    assert "Max-Age=43200" in cookie  # 12 hours


def test_only_a_hash_of_the_token_is_stored(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)

    log_in(client)

    token = client.cookies[SESSION_COOKIE]
    [session] = sessions_for(db, adviser)
    assert session.token_hash != token
    assert session.token_hash == hashlib.sha256(token.encode()).hexdigest()


def test_session_records_times_and_firm(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)

    log_in(client)

    [session] = sessions_for(db, adviser)
    assert session.firm_id == adviser.firm_id
    assert session.created_at == clock.now
    assert session.expires_at == clock.now.replace(hour=21)  # 9am + 12 hours
    assert session.two_factor_completed_at is None
    assert session.ended_at is None


def test_each_login_gets_a_new_token(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)

    log_in(client)
    first = client.cookies[SESSION_COOKIE]
    log_in(client)

    assert client.cookies[SESSION_COOKIE] != first


def test_email_is_matched_ignoring_case(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)

    assert log_in(client, email=" SAM@Example.com ").status_code == 200


def test_successful_login_records_last_login(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)

    log_in(client)

    db.refresh(adviser)
    assert adviser.last_login_at == clock.now


def test_old_password_hash_is_upgraded_on_login(
    client: TestClient, db: Session, clock: Clock
) -> None:
    old_hash = Argon2Hasher(time_cost=1, memory_cost=8192).hash(PASSWORD)
    adviser = make_adviser(db, make_firm(db), password_hash=old_hash)

    assert log_in(client, email=adviser.email).status_code == 200

    db.refresh(adviser)
    assert adviser.password_hash != old_hash
    assert check_password(PASSWORD, adviser.password_hash).valid


# --- Failed logins: always the same message ---


def test_wrong_password_fails(client: TestClient, db: Session, clock: Clock) -> None:
    adviser_with_password(db)

    response = log_in(client, password="wrong-password-123")

    assert response.status_code == 401
    assert response.json() == FAILED
    assert SESSION_COOKIE not in client.cookies


def test_unknown_email_fails_with_same_message(
    client: TestClient, db: Session, clock: Clock
) -> None:
    response = log_in(client, email="nobody@example.com")

    assert response.status_code == 401
    assert response.json() == FAILED


def test_deactivated_adviser_fails_with_same_message(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)
    adviser.is_active = False
    db.flush()

    response = log_in(client)

    assert response.status_code == 401
    assert response.json() == FAILED
    assert sessions_for(db, adviser) == []


def test_failed_attempt_is_saved(client: TestClient, db: Session, clock: Clock) -> None:
    # The count must survive the failed request (it isn't rolled back).
    adviser = adviser_with_password(db)

    log_in(client, password="wrong-password-123")

    db.refresh(adviser)
    assert adviser.failed_login_count == 1


def test_successful_login_resets_failed_count(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)
    for _ in range(3):
        log_in(client, password="wrong-password-123")

    log_in(client)

    db.refresh(adviser)
    assert adviser.failed_login_count == 0


# --- Pausing after 10 wrong passwords ---


def test_ten_wrong_passwords_pause_the_account(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)
    for _ in range(9):
        assert log_in(client, password="wrong-password-123").status_code == 401
    assert log_in(client, password="wrong-password-123").status_code == 401  # 10th

    # Even the right password is refused during the pause.
    response = log_in(client)

    assert response.status_code == 429
    assert response.json() == {
        "detail": "Too many incorrect attempts. Please wait 15 minutes and try again."
    }


def test_nine_wrong_passwords_do_not_pause(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)
    for _ in range(9):
        log_in(client, password="wrong-password-123")

    assert log_in(client).status_code == 200


def test_pause_ends_after_15_minutes(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)
    for _ in range(10):
        log_in(client, password="wrong-password-123")

    clock.advance(minutes=14, seconds=59)
    assert log_in(client).status_code == 429

    clock.advance(seconds=1)
    assert log_in(client).status_code == 200


def test_pause_does_not_end_existing_sessions(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)
    # Someone else guesses wrong 10 times from another browser.
    other_browser = TestClient(client.app, base_url="https://testserver")
    for _ in range(10):
        log_in(other_browser, password="wrong-password-123")

    assert client.get("/auth/me").status_code == 200


# --- Using a session: /auth/me ---


def test_me_returns_the_logged_in_adviser(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = fully_logged_in(client, db, clock)

    response = client.get("/auth/me")

    assert response.status_code == 200
    assert response.json() == {
        "adviser_id": str(adviser.id),
        "email": adviser.email,
        "full_name": adviser.full_name,
        "firm_id": str(adviser.firm_id),
        "firm_name": adviser.firm.name,
    }


def test_me_without_a_cookie_is_401(client: TestClient, clock: Clock) -> None:
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Please log in."}


def test_made_up_token_is_401(client: TestClient, clock: Clock) -> None:
    use_session_token(client, "made-up-token")

    assert client.get("/auth/me").status_code == 401


def test_session_without_2fa_cannot_see_anything(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)
    log_in(client)

    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.json() == {"detail": "Two-factor authentication required."}


def test_deactivating_an_adviser_ends_their_sessions(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = fully_logged_in(client, db, clock)

    adviser.is_active = False
    db.flush()

    assert client.get("/auth/me").status_code == 401


# --- Timeouts ---


def test_session_ends_after_30_minutes_idle(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)

    clock.advance(minutes=30)

    response = client.get("/auth/me")
    assert response.status_code == 401
    assert response.json() == {"detail": "Your session has ended. Please log in again."}


def test_activity_keeps_the_session_alive(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)

    for _ in range(4):  # an hour and a half of activity, every 25 minutes
        clock.advance(minutes=25)
        assert client.get("/auth/me").status_code == 200


def test_session_ends_after_12_hours_however_active(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)

    for _ in range(35):  # active every 20 minutes for 11h40m
        clock.advance(minutes=20)
        assert client.get("/auth/me").status_code == 200

    clock.advance(minutes=20)  # 12 hours after login
    assert client.get("/auth/me").status_code == 401


# --- Logging out ---


def test_logout_ends_the_session(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = fully_logged_in(client, db, clock)
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/auth/logout")

    assert response.status_code == 204
    [session] = sessions_for(db, adviser)
    assert session.ended_at == clock.now
    # The old token no longer works, even if someone kept a copy.
    use_session_token(client, token)
    assert client.get("/auth/me").status_code == 401


def test_logout_clears_the_cookie(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)

    response = client.post("/auth/logout")

    assert 'casetrack_session=""' in response.headers["set-cookie"]
    assert SESSION_COOKIE not in client.cookies


def test_logout_without_a_session_is_fine(client: TestClient, clock: Clock) -> None:
    assert client.post("/auth/logout").status_code == 204


def test_logging_out_one_browser_keeps_others_logged_in(
    client: TestClient, db: Session, clock: Clock
) -> None:
    fully_logged_in(client, db, clock)
    laptop_token = client.cookies[SESSION_COOKIE]
    log_in(client)  # a second browser (we reuse the client, so save its token)
    desktop_token = client.cookies[SESSION_COOKIE]
    for session in db.scalars(select(AdviserSession)):
        session.two_factor_completed_at = clock.now
    db.flush()

    client.post("/auth/logout")  # logs out the desktop

    use_session_token(client, laptop_token)
    assert client.get("/auth/me").status_code == 200
    use_session_token(client, desktop_token)
    assert client.get("/auth/me").status_code == 401
