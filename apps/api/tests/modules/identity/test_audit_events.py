"""What the identity module writes to the audit log, through the real API."""

import json

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.identity.models import Adviser
from app.scripts import reset_two_factor
from tests.audit_helpers import actions, audit_events
from tests.auth_helpers import TEST_PASSWORD, logged_in_adviser
from tests.conftest import Clock
from tests.factories import make_adviser, make_firm


def adviser_with_password(db: Session, email: str = "sam@example.com") -> Adviser:
    return make_adviser(
        db, make_firm(db), email=email, password_hash=hash_password(TEST_PASSWORD)
    )


def log_in(client: TestClient, password: str = TEST_PASSWORD) -> int:
    response = client.post(
        "/auth/login", json={"email": "sam@example.com", "password": password}
    )
    return response.status_code


# --- Sign-up ---


def test_signing_up_a_new_firm(client: TestClient, db: Session, clock: Clock) -> None:
    data = client.post(
        "/auth/signup",
        json={
            "firm_name": "Example Ltd",
            "email": "sam@example.com",
            "full_name": "Sam Example",
            "password": TEST_PASSWORD,
        },
    ).json()

    events = {e.action: e for e in audit_events(db)}
    assert set(events) == {"firm.created", "adviser.signed_up"}
    assert str(events["firm.created"].entity_id) == data["firm_id"]
    assert str(events["adviser.signed_up"].entity_id) == data["adviser_id"]
    assert events["adviser.signed_up"].details == {"joined_with": "new_firm"}
    for event in events.values():
        assert str(event.adviser_id) == data["adviser_id"]
        assert str(event.firm_id) == data["firm_id"]


def test_joining_with_an_invite(client: TestClient, db: Session, clock: Clock) -> None:
    firm = make_firm(db)
    client.post(
        "/auth/signup",
        json={
            "invite_code": firm.invite_code,
            "email": "jo@example.com",
            "full_name": "Jo Example",
            "password": TEST_PASSWORD,
        },
    )

    [event] = audit_events(db)
    assert event.action == "adviser.signed_up"
    assert event.firm_id == firm.id
    assert event.details == {"joined_with": "invite_code"}


def test_failed_sign_up_records_nothing(
    client: TestClient, db: Session, clock: Clock
) -> None:
    # The request is rolled back, and its audit events with it.
    adviser_with_password(db)

    client.post(
        "/auth/signup",
        json={
            "firm_name": "Another Ltd",
            "email": "sam@example.com",  # already taken
            "full_name": "Sam Again",
            "password": TEST_PASSWORD,
        },
    )

    assert audit_events(db) == []


# --- Logging in ---


def test_successful_password_login(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)

    log_in(client)

    [event] = audit_events(db)
    assert event.action == "login.succeeded"
    assert event.adviser_id == adviser.id
    assert event.entity_type == "session"


def test_wrong_password(client: TestClient, db: Session, clock: Clock) -> None:
    adviser_with_password(db)

    log_in(client, password="wrong-password-123")

    [event] = audit_events(db)
    assert event.action == "login.failed"
    assert event.details == {"reason": "wrong_password"}


def test_tenth_wrong_password_records_the_pause_and_later_attempts(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser_with_password(db)
    for _ in range(10):
        log_in(client, password="wrong-password-123")

    log_in(client)  # right password, but paused

    assert actions(db) == sorted(
        ["login.failed"] * 10 + ["login.paused", "login.blocked_paused"]
    )


def test_deactivated_adviser(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = adviser_with_password(db)
    adviser.is_active = False
    db.flush()

    log_in(client)

    [event] = audit_events(db)
    assert event.action == "login.failed"
    assert event.details == {"reason": "deactivated"}


def test_unknown_email_records_nothing(
    client: TestClient, clock: Clock, db: Session
) -> None:
    # No firm to file it under; goes to security monitoring once deployed.
    log_in(client)

    assert audit_events(db) == []


def test_logout(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = logged_in_adviser(client, db, clock)

    client.post("/auth/logout")

    assert "logout" in actions(db, adviser.id)


# --- Two-factor authentication ---


def test_setting_up_2fa(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = logged_in_adviser(client, db, clock)

    assert actions(db, adviser.id) == ["login.succeeded", "two_factor.enabled"]


def test_logging_in_with_a_code(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = adviser_with_password(db)
    log_in(client)
    secret = client.post("/auth/2fa/setup").json()["secret"]
    client.post("/auth/2fa/confirm", json={"code": pyotp.TOTP(secret).at(clock.now)})
    client.post("/auth/logout")
    clock.advance(minutes=1)
    log_in(client)

    client.post("/auth/2fa/verify", json={"code": pyotp.TOTP(secret).at(clock.now)})

    assert "two_factor.passed" in actions(db, adviser.id)


def test_wrong_codes_and_too_many(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = adviser_with_password(db)
    log_in(client)
    client.post("/auth/2fa/setup")

    for _ in range(5):
        client.post("/auth/2fa/confirm", json={"code": "000000"})

    recorded = actions(db, adviser.id)
    assert recorded.count("two_factor.failed") == 5
    assert recorded.count("two_factor.too_many_failures") == 1


def test_using_a_recovery_code(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = adviser_with_password(db)
    log_in(client)
    secret = client.post("/auth/2fa/setup").json()["secret"]
    codes = client.post(
        "/auth/2fa/confirm", json={"code": pyotp.TOTP(secret).at(clock.now)}
    ).json()["recovery_codes"]
    client.post("/auth/logout")
    clock.advance(minutes=1)
    log_in(client)

    client.post("/auth/2fa/recover", json={"code": codes[0]})

    [event] = [e for e in audit_events(db) if e.action == "recovery_code.used"]
    assert event.adviser_id == adviser.id
    assert event.details == {"remaining_recovery_codes": 9}


def test_admin_2fa_reset(db: Session, session_factory: object) -> None:
    adviser = adviser_with_password(db)

    reset_two_factor.main(["sam@example.com"], session_factory)  # type: ignore[arg-type]

    [event] = audit_events(db)
    assert event.action == "two_factor.reset"
    assert event.entity_id == adviser.id
    assert event.details == {"by": "admin_script"}


# --- Firm ---


def test_regenerating_the_invite_code(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = logged_in_adviser(client, db, clock)

    client.post("/firm/invite/regenerate")

    [event] = [e for e in audit_events(db) if e.action == "invite_code.regenerated"]
    assert event.entity_id == adviser.firm_id


# --- No personal data ---


def test_details_never_contain_personal_data(
    client: TestClient, db: Session, clock: Clock
) -> None:
    # Run through most events, then check no name or email leaked into details.
    client.post(
        "/auth/signup",
        json={
            "firm_name": "Distinctive Firm Name",
            "email": "sam@example.com",
            "full_name": "Distinctive Person",
            "password": TEST_PASSWORD,
        },
    )
    log_in(client, password="wrong-password-123")
    log_in(client)
    secret = client.post("/auth/2fa/setup").json()["secret"]
    client.post("/auth/2fa/confirm", json={"code": "000000"})
    client.post("/auth/2fa/confirm", json={"code": pyotp.TOTP(secret).at(clock.now)})
    client.post("/firm/invite/regenerate")
    client.post("/auth/logout")

    everything = json.dumps([e.details for e in audit_events(db)])
    assert len(audit_events(db)) >= 8
    for personal in ("sam@example.com", "Distinctive Person", "Distinctive Firm Name"):
        assert personal not in everything
