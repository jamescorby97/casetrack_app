"""Notes on cases: added through the API, never edited or deleted."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from app.modules.cases.models import NOTE_MAX_LENGTH, Case, CaseNote
from tests.audit_helpers import audit_events
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock
from tests.factories import make_adviser, make_case, make_client, make_firm


@pytest.fixture
def case_id(client: TestClient, db: Session, clock: Clock) -> str:
    """Log in and create a client and a case to write notes on."""
    logged_in_adviser(client, db, clock)
    client_id = client.post(
        "/clients", json={"first_applicant": {"first_name": "Pat", "last_name": "E"}}
    ).json()["id"]
    created: str = client.post(
        f"/clients/{client_id}/cases", json={"mortgage_type": "ftb"}
    ).json()["id"]
    return created


def add_note(client: TestClient, case_id: str, body: Any) -> Any:
    return client.post(f"/cases/{case_id}/notes", json={"body": body})


def notes_on_page(client: TestClient, case_id: str) -> list[str]:
    return [n["body"] for n in client.get(f"/cases/{case_id}").json()["notes"]]


# --- Adding ---


def test_add_a_note(client: TestClient, case_id: str, clock: Clock) -> None:
    response = add_note(client, case_id, "  Called client, waiting on payslips.  ")

    assert response.status_code == 201
    data = response.json()
    assert data["body"] == "Called client, waiting on payslips."  # trimmed
    assert data["created_at"] == "2027-01-04T09:00:00Z"
    uuid.UUID(data["id"])


def test_case_page_shows_notes_newest_first(
    client: TestClient, case_id: str, clock: Clock
) -> None:
    for body in ["First call", "Docs received", "Sent to lender"]:
        add_note(client, case_id, body)
        clock.advance(minutes=1)

    assert notes_on_page(client, case_id) == [
        "Sent to lender",
        "Docs received",
        "First call",
    ]


def test_new_case_has_no_notes(client: TestClient, case_id: str) -> None:
    assert notes_on_page(client, case_id) == []


def test_line_breaks_are_kept(client: TestClient, case_id: str) -> None:
    add_note(client, case_id, "Line one\nLine two")

    assert notes_on_page(client, case_id) == ["Line one\nLine two"]


def test_longest_allowed_note(client: TestClient, case_id: str) -> None:
    assert add_note(client, case_id, "x" * NOTE_MAX_LENGTH).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"body": ""},
        {"body": "   "},
        {"body": "x" * (NOTE_MAX_LENGTH + 1)},
        {"body": None},
        {},
        {"body": "Hi", "created_at": "2020-01-01T00:00:00Z"},  # no backdating
    ],
)
def test_invalid_notes_are_rejected(
    client: TestClient, case_id: str, body: dict[str, Any]
) -> None:
    response = client.post(f"/cases/{case_id}/notes", json=body)

    assert response.status_code == 422
    assert notes_on_page(client, case_id) == []


def test_notes_can_be_added_to_a_not_proceeding_case(
    client: TestClient, case_id: str
) -> None:
    client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "withdrawn"})

    response = add_note(client, case_id, "Client may come back in March.")

    assert response.status_code == 201
    assert notes_on_page(client, case_id) == ["Client may come back in March."]


def test_note_on_an_unknown_case_is_404(client: TestClient, case_id: str) -> None:
    response = add_note(client, str(uuid.uuid4()), "Hello")

    assert response.status_code == 404
    assert response.json() == {"detail": "Case not found."}


def test_adding_a_note_needs_a_login(client: TestClient) -> None:
    assert add_note(client, str(uuid.uuid4()), "Hello").status_code == 401


def test_adding_a_note_is_audited_without_its_text(
    client: TestClient, case_id: str, db: Session
) -> None:
    note_id = add_note(client, case_id, "Secret detail").json()["id"]

    events = [e for e in audit_events(db) if e.action == "case.note_added"]

    assert len(events) == 1
    assert str(events[0].entity_id) == case_id
    assert events[0].details == {"note_id": note_id}


# --- Fixed once written ---


def test_there_is_no_way_to_edit_or_delete_a_note(
    client: TestClient, case_id: str
) -> None:
    note_id = add_note(client, case_id, "Hello").json()["id"]

    for method in ("PATCH", "PUT", "DELETE"):
        response = client.request(method, f"/cases/{case_id}/notes/{note_id}")
        assert response.status_code in (404, 405), method
    assert notes_on_page(client, case_id) == ["Hello"]


@pytest.fixture
def note(db: Session) -> CaseNote:
    case = make_case(db, make_client(db, make_adviser(db, make_firm(db))))
    note = CaseNote(
        firm_id=case.firm_id,
        adviser_id=case.adviser_id,
        case_id=case.id,
        body="Hello",
        created_at=func.now(),
    )
    db.add(note)
    db.flush()
    return note


def test_app_cannot_edit_a_note_even_in_its_own_firm(
    db: Session, note: CaseNote
) -> None:
    # Even the note's own adviser, with row-level security satisfied: the
    # app's database role has no UPDATE right on case_notes.
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(update(CaseNote).values(body="Changed"))


def test_app_cannot_delete_a_note(db: Session, note: CaseNote) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(delete(CaseNote))


@pytest.mark.parametrize("body", ["", "   ", "x" * (NOTE_MAX_LENGTH + 1)])
def test_database_rejects_empty_or_overlong_notes(
    db: Session, note: CaseNote, body: str
) -> None:
    case = db.get(Case, note.case_id)
    assert case is not None
    db.add(
        CaseNote(
            firm_id=case.firm_id,
            adviser_id=case.adviser_id,
            case_id=case.id,
            body=body,
            created_at=func.now(),
        )
    )

    with pytest.raises(IntegrityError, match="ck_case_notes_body_length"):
        db.flush()
