"""Advisers can only ever see and change their OWN clients.

Checked twice: through the API (as a real attack would come), and directly in
the database with no filtering by our code (row-level security on its own).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.modules.clients.models import Client
from app.modules.identity.models import Adviser
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock
from tests.factories import act_as, make_adviser, make_client, make_firm

# --- Through the API ---


@pytest.fixture
def alice(client: TestClient, db: Session, clock: Clock) -> Adviser:
    return logged_in_adviser(client, db, clock, email="alice@example.com")


@pytest.fixture
def alices_client_id(client: TestClient, alice: Adviser) -> str:
    """Alice (logged in) creates a client."""
    response = client.post(
        "/clients",
        json={
            "client_reference": "CLA000123",
            "first_applicant": {"first_name": "Pat", "last_name": "Private"},
        },
    )
    client_id: str = response.json()["id"]
    return client_id


@pytest.fixture(params=["colleague", "other_firm"])
def intruder(
    request: pytest.FixtureRequest,
    client: TestClient,
    db: Session,
    clock: Clock,
    alice: Adviser,
    alices_client_id: str,
) -> str:
    """Then log the test client in as Alice's colleague, or someone in another firm."""
    if request.param == "colleague":
        logged_in_adviser(client, db, clock, firm=alice.firm, email="andy@example.com")
    else:
        logged_in_adviser(client, db, clock, email="bella@example.com")
    return str(request.param)


def test_cannot_view_someone_elses_client(
    client: TestClient, alices_client_id: str, intruder: str
) -> None:
    response = client.get(f"/clients/{alices_client_id}")

    assert response.status_code == 404


def test_cannot_edit_someone_elses_client(
    client: TestClient, alices_client_id: str, intruder: str
) -> None:
    response = client.patch(
        f"/clients/{alices_client_id}", json={"client_reference": "STOLEN"}
    )

    assert response.status_code == 404


def test_someone_elses_clients_are_not_listed(
    client: TestClient, alices_client_id: str, intruder: str
) -> None:
    assert client.get("/clients").json() == {"clients": []}


def test_same_reference_does_not_clash_with_someone_elses(
    client: TestClient, alices_client_id: str, intruder: str
) -> None:
    # Duplicate checks are per adviser, so this neither fails nor reveals
    # that Alice has a client with this reference.
    response = client.post(
        "/clients",
        json={
            "client_reference": "CLA000123",
            "first_applicant": {"first_name": "A", "last_name": "B"},
        },
    )

    assert response.status_code == 201


# --- In the database, with no filtering by our code ---


def test_rls_hides_colleagues_clients(db: Session) -> None:
    firm = make_firm(db)
    alice, andy = make_adviser(db, firm), make_adviser(db, firm)
    make_client(db, alice)
    make_client(db, andy)

    act_as(db, alice)

    owners = db.scalars(select(Client.adviser_id)).all()
    assert owners == [alice.id]


def test_rls_hides_everything_from_another_firm(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    make_client(db, alice)

    act_as(db, bella)

    assert db.scalar(select(func.count()).select_from(Client)) == 0


def test_rls_blocks_changing_someone_elses_client(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices = make_client(db, alice)

    act_as(db, bella)
    result = db.execute(
        update(Client)
        .where(Client.id == alices.id)
        .values(first_applicant_last_name="Hacked")
    )

    assert result.rowcount == 0  # type: ignore[attr-defined]


def test_rls_blocks_creating_a_client_for_someone_else(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))

    act_as(db, bella)
    db.add(
        Client(
            firm_id=alice.firm_id,
            adviser_id=alice.id,
            first_applicant_first_name="Planted",
            first_applicant_last_name="Client",
            created_at=func.now(),
            updated_at=func.now(),
        )
    )

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.flush()
