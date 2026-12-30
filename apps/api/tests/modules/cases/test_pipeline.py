"""The pipeline and "needs action" lists, through the real API.

The test clock starts at 09:00 UTC on Monday 4 January 2027 (winter, so UK
time is the same as UTC) unless a test moves it.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.clients import service as clients
from app.modules.identity.models import Adviser
from app.modules.identity.service import SessionContext
from tests.audit_helpers import audit_events
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock
from tests.factories import as_owner, make_adviser, make_client, make_firm


@pytest.fixture
def alice(client: TestClient, db: Session, clock: Clock) -> Adviser:
    return logged_in_adviser(client, db, clock, email="alice@example.com")


def new_client(client: TestClient, last_name: str = "Evans", **extra: Any) -> str:
    body = {"first_applicant": {"first_name": "Pat", "last_name": last_name}} | extra
    created: str = client.post("/clients", json=body).json()["id"]
    return created


def new_case(client: TestClient, client_id: str, **body: Any) -> str:
    created: str = client.post(
        f"/clients/{client_id}/cases", json={"mortgage_type": "ftb"} | body
    ).json()["id"]
    return created


def pipeline_ids(client: TestClient, query: str = "") -> list[str]:
    return [c["id"] for c in client.get(f"/cases{query}").json()["cases"]]


def complete(client: TestClient, case_id: str) -> None:
    client.post(f"/cases/{case_id}/stage", json={"stage": "complete"})


def drop(client: TestClient, case_id: str) -> None:
    client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "withdrawn"})


# --- Pipeline ---


def test_pipeline_shows_cases_with_their_clients_names(
    client: TestClient, alice: Adviser
) -> None:
    household = new_client(
        client,
        client_reference="cla000123",
        second_applicant={"first_name": "Sam", "last_name": "Evans"},
    )
    case_id = new_case(client, household, lender="Example Bank")

    [row] = client.get("/cases").json()["cases"]

    assert row["id"] == case_id
    assert row["client_id"] == household
    assert row["client_name"] == "Pat Evans & Sam Evans"
    assert row["client_reference"] == "CLA000123"
    assert row["lender"] == "Example Bank"
    assert row["stage"] == "new_lead"


def test_pipeline_is_empty_with_no_cases(client: TestClient, alice: Adviser) -> None:
    assert client.get("/cases").json() == {"cases": []}


def test_pipeline_leaves_out_complete_and_not_proceeding_by_default(
    client: TestClient, alice: Adviser
) -> None:
    client_id = new_client(client)
    active = new_case(client, client_id)
    done = new_case(client, client_id)
    complete(client, done)
    fell_through = new_case(client, client_id)
    drop(client, fell_through)

    assert pipeline_ids(client) == [active]
    assert set(pipeline_ids(client, "?include=complete")) == {active, done}
    assert set(pipeline_ids(client, "?include=not_proceeding")) == {
        active,
        fell_through,
    }
    assert set(pipeline_ids(client, "?include=complete&include=not_proceeding")) == {
        active,
        done,
        fell_through,
    }


def test_pipeline_is_ordered_by_next_contact_date_blanks_last(
    client: TestClient, alice: Adviser
) -> None:
    client_id = new_client(client)
    no_date = new_case(client, client_id)
    later = new_case(client, client_id, next_contact_date="2027-03-01")
    sooner = new_case(client, client_id, next_contact_date="2027-01-10")

    assert pipeline_ids(client) == [sooner, later, no_date]


def test_unknown_include_is_rejected(client: TestClient, alice: Adviser) -> None:
    assert client.get("/cases?include=everything").status_code == 422


def test_viewing_the_pipeline_is_audited(
    client: TestClient, alice: Adviser, db: Session
) -> None:
    new_case(client, new_client(client))

    client.get("/cases?include=complete")

    [event] = [e for e in audit_events(db) if e.action == "pipeline.viewed"]
    assert event.details == {"count": 1, "include": ["complete"]}


# --- Needs action ---


def needs_action(client: TestClient) -> Any:
    response = client.get("/cases/needs-action")
    assert response.status_code == 200
    return response.json()


def due_ids(data: Any) -> list[tuple[str, int]]:
    return [(c["id"], c["days_overdue"]) for c in data["due"]]


def test_needs_action_shows_due_and_overdue_cases(
    client: TestClient, alice: Adviser
) -> None:
    client_id = new_client(client)
    today = new_case(client, client_id, next_contact_date="2027-01-04")
    last_week = new_case(client, client_id, next_contact_date="2026-12-28")
    yesterday = new_case(client, client_id, next_contact_date="2027-01-03")
    new_case(client, client_id, next_contact_date="2027-01-05")  # tomorrow: not yet

    data = needs_action(client)

    # Most overdue first; due today counts as 0 days overdue.
    assert due_ids(data) == [(last_week, 7), (yesterday, 1), (today, 0)]
    assert data["due"][0]["client_name"] == "Pat Evans"


def test_cases_with_no_next_contact_date_are_listed_separately(
    client: TestClient, alice: Adviser, clock: Clock
) -> None:
    client_id = new_client(client)
    older = new_case(client, client_id)
    clock.advance(minutes=1)
    newer = new_case(client, client_id)

    data = needs_action(client)

    assert data["due"] == []
    assert [c["id"] for c in data["no_next_contact"]] == [older, newer]


def test_complete_and_not_proceeding_cases_never_need_action(
    client: TestClient, alice: Adviser
) -> None:
    client_id = new_client(client)
    for _ in range(2):  # one overdue, one with no date, for each
        done = new_case(client, client_id, next_contact_date="2027-01-01")
        complete(client, done)
        done_no_date = new_case(client, client_id)
        complete(client, done_no_date)
    fell_through = new_case(client, client_id, next_contact_date="2027-01-01")
    drop(client, fell_through)
    fell_through_no_date = new_case(client, client_id)
    drop(client, fell_through_no_date)

    assert needs_action(client) == {"due": [], "no_next_contact": []}


def test_needs_action_uses_the_uk_date_not_utc(
    client: TestClient, db: Session, clock: Clock
) -> None:
    clock.now = datetime(2027, 6, 1, 22, 50, tzinfo=UTC)  # summer: BST is UTC+1
    logged_in_adviser(client, db, clock)
    case_id = new_case(client, new_client(client), next_contact_date="2027-06-02")

    # 22:55 UTC on 1 June is 23:55 BST: still 1 June in the UK.
    clock.now = datetime(2027, 6, 1, 22, 55, tzinfo=UTC)
    before_midnight = needs_action(client)
    # 23:05 UTC on 1 June is 00:05 BST on 2 June: due today in the UK.
    clock.now = datetime(2027, 6, 1, 23, 5, tzinfo=UTC)
    after_midnight = needs_action(client)

    assert due_ids(before_midnight) == []
    assert due_ids(after_midnight) == [(case_id, 0)]


def test_viewing_needs_action_is_audited(
    client: TestClient, alice: Adviser, db: Session
) -> None:
    new_case(client, new_client(client))

    needs_action(client)

    [event] = [e for e in audit_events(db) if e.action == "needs_action.viewed"]
    assert event.details == {"count": 1}


def test_lists_need_a_login(client: TestClient) -> None:
    assert client.get("/cases").status_code == 401
    assert client.get("/cases/needs-action").status_code == 401


# --- Only your own cases ---


@pytest.mark.parametrize("who", ["colleague", "other_firm"])
def test_lists_never_show_someone_elses_cases(
    client: TestClient, db: Session, clock: Clock, alice: Adviser, who: str
) -> None:
    client_id = new_client(client)
    new_case(client, client_id, next_contact_date="2027-01-01")  # due
    new_case(client, client_id)  # no next contact date
    assert len(client.get("/cases").json()["cases"]) == 2  # Alice sees them

    firm = alice.firm if who == "colleague" else None
    logged_in_adviser(client, db, clock, firm=firm, email="intruder@example.com")

    for query in ("", "?include=complete&include=not_proceeding"):
        assert client.get(f"/cases{query}").json() == {"cases": []}
    assert needs_action(client) == {"due": [], "no_next_contact": []}


def test_client_summaries_only_include_your_own_clients(db: Session) -> None:
    # As the owner, so row-level security is off: only the explicit adviser
    # filter in clients.summaries stands between Andy and Alice's client.
    firm = make_firm(db)
    alice, andy = make_adviser(db, firm), make_adviser(db, firm)
    alices_client = make_client(db, alice)
    andys_client = make_client(db, andy)
    andy_logged_in = SessionContext(
        session_id=andy.id,  # not used by summaries
        adviser_id=andy.id,
        firm_id=firm.id,
        two_factor_completed=True,
    )

    with as_owner(db):
        summaries = clients.summaries(
            db, user=andy_logged_in, client_ids=[alices_client.id, andys_client.id]
        )

    assert set(summaries) == {andys_client.id}
