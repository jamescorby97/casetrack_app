"""Logging a test client in, the real way: password, then 2FA through the API.

Most tests for other modules just need "a logged-in adviser":

    adviser = logged_in_adviser(client, db, clock)
    response = client.get("/cases")

Each call logs the client in as a new adviser (in a new firm unless one is
given), replacing whoever it was logged in as before.
"""

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.identity.models import Adviser, Firm
from tests.conftest import Clock
from tests.factories import make_adviser, make_firm

TEST_PASSWORD = "blue-kettle-river-42"


def logged_in_adviser(
    client: TestClient,
    db: Session,
    clock: Clock,
    *,
    firm: Firm | None = None,
    email: str | None = None,
) -> Adviser:
    adviser = make_adviser(
        db,
        firm or make_firm(db),
        email=email,
        password_hash=hash_password(TEST_PASSWORD),
    )
    client.cookies.clear()
    response = client.post(
        "/auth/login", json={"email": adviser.email, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text

    secret = client.post("/auth/2fa/setup").json()["secret"]
    response = client.post(
        "/auth/2fa/confirm", json={"code": pyotp.TOTP(secret).at(clock.now)}
    )
    assert response.status_code == 200, response.text
    return adviser
