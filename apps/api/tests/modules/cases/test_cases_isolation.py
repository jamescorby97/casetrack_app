"""Advisers can only ever see and change their OWN cases and stage history."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.modules.cases.models import Case, CaseNote, StageEvent
from app.modules.identity.models import Adviser
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock
from tests.factories import (
    act_as,
    as_owner,
    make_adviser,
    make_case,
    make_client,
    make_firm,
)


@pytest.fixture
def alice(client: TestClient, db: Session, clock: Clock) -> Adviser:
    return logged_in_adviser(client, db, clock, email="alice@example.com")


@pytest.fixture
def alices(client: TestClient, alice: Adviser) -> dict[str, str]:
    """Alice's client and case ids."""
    client_id = client.post(
        "/clients", json={"first_applicant": {"first_name": "Pat", "last_name": "P"}}
    ).json()["id"]
    case_id = client.post(
        f"/clients/{client_id}/cases", json={"mortgage_type": "ftb"}
    ).json()["id"]
    return {"client_id": client_id, "case_id": case_id}


@pytest.fixture(params=["colleague", "other_firm"])
def intruder(
    request: pytest.FixtureRequest,
    client: TestClient,
    db: Session,
    clock: Clock,
    alice: Adviser,
    alices: dict[str, str],
) -> None:
    if request.param == "colleague":
        logged_in_adviser(client, db, clock, firm=alice.firm, email="andy@example.com")
    else:
        logged_in_adviser(client, db, clock, email="bella@example.com")


def attempts(client: TestClient, ids: dict[str, str]) -> dict[str, Any]:
    client_id, case_id = ids["client_id"], ids["case_id"]
    return {
        "create on their client": client.post(
            f"/clients/{client_id}/cases", json={"mortgage_type": "ftb"}
        ),
        "list their client's cases": client.get(f"/clients/{client_id}/cases"),
        "view": client.get(f"/cases/{case_id}"),
        "edit": client.patch(f"/cases/{case_id}", json={"lender": "Stolen"}),
        "move stage": client.post(
            f"/cases/{case_id}/stage", json={"stage": "complete"}
        ),
        "not proceeding": client.post(
            f"/cases/{case_id}/not-proceeding", json={"reason": "other"}
        ),
        "reopen": client.post(f"/cases/{case_id}/reopen"),
        "add a note": client.post(f"/cases/{case_id}/notes", json={"body": "Hi"}),
    }


def test_every_case_endpoint_is_404_for_someone_else(
    client: TestClient, alices: dict[str, str], intruder: None
) -> None:
    statuses = {name: r.status_code for name, r in attempts(client, alices).items()}

    assert statuses == dict.fromkeys(statuses, 404)


def test_nothing_was_changed_by_the_attempts(
    client: TestClient,
    db: Session,
    alice: Adviser,
    alices: dict[str, str],
    intruder: None,
) -> None:
    attempts(client, alices)

    act_as(db, alice)
    db.expire_all()
    case = db.get(Case, alices["case_id"])
    assert case is not None
    assert (case.stage, case.lender, case.not_proceeding_reason) == (
        "new_lead",
        None,
        None,
    )
    assert db.scalar(select(func.count()).select_from(Case)) == 1
    assert db.scalar(select(func.count()).select_from(CaseNote)) == 0


# --- In the database, with no filtering by our code ---


def test_rls_hides_colleagues_cases_history_and_notes(db: Session) -> None:
    firm = make_firm(db)
    alice, andy = make_adviser(db, firm), make_adviser(db, firm)
    alices_case = make_case(db, make_client(db, alice))
    act_as(db, alice)
    db.add(
        StageEvent(
            firm_id=firm.id,
            adviser_id=alice.id,
            case_id=alices_case.id,
            to_stage="new_lead",
            changed_at=func.now(),
        )
    )
    db.add(
        CaseNote(
            firm_id=firm.id,
            adviser_id=alice.id,
            case_id=alices_case.id,
            body="Alice's note",
            created_at=func.now(),
        )
    )
    db.flush()
    for model in (Case, StageEvent, CaseNote):  # Alice sees her own rows
        assert db.scalar(select(func.count()).select_from(model)) == 1

    act_as(db, andy)

    for model in (Case, StageEvent, CaseNote):
        assert db.scalar(select(func.count()).select_from(model)) == 0


def test_rls_blocks_changing_someone_elses_case(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices_case = make_case(db, make_client(db, alice))

    act_as(db, bella)
    result = db.execute(
        update(Case).where(Case.id == alices_case.id).values(stage="complete")
    )

    assert result.rowcount == 0  # type: ignore[attr-defined]


def test_rls_blocks_a_case_on_someone_elses_client(db: Session) -> None:
    # Bella tries to plant a case in Alice's name, on Alice's client.
    # Row-level security refuses: Bella can only write rows that are her own.
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices_client = make_client(db, alice)

    act_as(db, bella)
    db.add(
        Case(
            firm_id=alice.firm_id,
            adviser_id=alice.id,
            client_id=alices_client.id,
            mortgage_type="ftb",
            stage="new_lead",
            created_at=func.now(),
            updated_at=func.now(),
        )
    )

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.flush()


# --- The database links a case to its client's OWN adviser ---
# Checked as the owner (no row-level security), so only the composite foreign
# keys stand in the way.


def test_database_refuses_a_case_on_another_advisers_client(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices_client = make_client(db, alice)

    with (
        pytest.raises(IntegrityError, match="fk_cases_client_same_adviser"),
        as_owner(db),
    ):
        db.add(
            Case(
                firm_id=bella.firm_id,
                adviser_id=bella.id,  # Bella's case...
                client_id=alices_client.id,  # ...on Alice's client
                mortgage_type="ftb",
                stage="new_lead",
                created_at=func.now(),
                updated_at=func.now(),
            )
        )
        db.flush()


def test_database_refuses_a_stage_event_on_another_advisers_case(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices_case = make_case(db, make_client(db, alice))

    with (
        pytest.raises(IntegrityError, match="fk_stage_events_case_same_adviser"),
        as_owner(db),
    ):
        db.add(
            StageEvent(
                firm_id=bella.firm_id,
                adviser_id=bella.id,
                case_id=alices_case.id,
                to_stage="complete",
                changed_at=func.now(),
            )
        )
        db.flush()


def test_database_refuses_a_note_on_another_advisers_case(db: Session) -> None:
    alice = make_adviser(db, make_firm(db))
    bella = make_adviser(db, make_firm(db))
    alices_case = make_case(db, make_client(db, alice))

    with (
        pytest.raises(IntegrityError, match="fk_case_notes_case_same_adviser"),
        as_owner(db),
    ):
        db.add(
            CaseNote(
                firm_id=bella.firm_id,
                adviser_id=bella.id,
                case_id=alices_case.id,
                body="Planted",
                created_at=func.now(),
            )
        )
        db.flush()
