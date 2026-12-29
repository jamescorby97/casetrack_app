"""Cases through the real API."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.audit_helpers import audit_events
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock


@pytest.fixture
def client_id(client: TestClient, db: Session, clock: Clock) -> str:
    """Log in and create a client to hang cases on."""
    logged_in_adviser(client, db, clock)
    response = client.post(
        "/clients", json={"first_applicant": {"first_name": "Pat", "last_name": "E"}}
    )
    created: str = response.json()["id"]
    return created


def new_case(client: TestClient, client_id: str, **body: Any) -> Any:
    return client.post(
        f"/clients/{client_id}/cases", json={"mortgage_type": "remortgage"} | body
    )


def move(client: TestClient, case_id: str, stage: str) -> Any:
    return client.post(f"/cases/{case_id}/stage", json={"stage": stage})


# --- Creating ---


def test_create_a_case(client: TestClient, client_id: str) -> None:
    response = new_case(
        client,
        client_id,
        mortgage_type="ftb",
        lender="Example Bank",
        loan_amount_pence=25_000_000,
        property_value_pence=30_000_000,
        expected_proc_fee_pence=125_000,
        next_contact_date="2027-01-11",
    )

    assert response.status_code == 201
    data = response.json()
    assert data["client_id"] == client_id
    assert data["stage"] == "new_lead"
    assert data["mortgage_type"] == "ftb"
    assert data["lender"] == "Example Bank"
    assert data["loan_amount_pence"] == 25_000_000
    assert data["expected_proc_fee_pence"] == 125_000
    assert data["actual_proc_fee_pence"] is None
    assert data["next_contact_date"] == "2027-01-11"
    assert data["not_proceeding_reason"] is None


def test_new_case_starts_its_history(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]

    history = client.get(f"/cases/{case_id}").json()["stage_history"]

    assert [(e["from_stage"], e["to_stage"]) for e in history] == [(None, "new_lead")]


@pytest.mark.parametrize(
    "body",
    [
        {"mortgage_type": "not_a_type"},
        {"loan_amount_pence": -1},
        {"loan_amount_pence": 12.5},  # pence must be whole numbers
        {"actual_proc_fee_pence": 100},  # not allowed until complete
        {"stage": "complete"},  # stage moves have their own endpoint
        {"lender": "x" * 101},
        {"next_contact_date": "next week"},
    ],
)
def test_invalid_cases_are_rejected(
    client: TestClient, client_id: str, body: dict[str, Any]
) -> None:
    assert new_case(client, client_id, **body).status_code == 422


def test_mortgage_type_is_required(client: TestClient, client_id: str) -> None:
    response = client.post(f"/clients/{client_id}/cases", json={})

    assert response.status_code == 422


def test_case_for_an_unknown_client_is_404(client: TestClient, client_id: str) -> None:
    response = new_case(client, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found."}


def test_list_a_clients_cases_newest_first(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    first = new_case(client, client_id, mortgage_type="ftb").json()["id"]
    clock.advance(minutes=1)
    second = new_case(client, client_id, mortgage_type="remortgage").json()["id"]

    response = client.get(f"/clients/{client_id}/cases")

    assert [c["id"] for c in response.json()["cases"]] == [second, first]


# --- Editing ---


def test_edit_changes_only_what_is_sent(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    case = new_case(client, client_id, lender="Example Bank").json()
    clock.advance(minutes=5)

    response = client.patch(
        f"/cases/{case['id']}", json={"next_contact_date": "2027-02-01"}
    )

    data = response.json()
    assert data["next_contact_date"] == "2027-02-01"
    assert data["lender"] == "Example Bank"
    assert data["updated_at"] > case["updated_at"]


def test_optional_fields_can_be_cleared(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id, lender="Example Bank").json()["id"]

    response = client.patch(f"/cases/{case_id}", json={"lender": None})

    assert response.json()["lender"] is None


def test_mortgage_type_cannot_be_cleared(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]

    response = client.patch(f"/cases/{case_id}", json={"mortgage_type": None})

    assert response.status_code == 422


# --- Stages ---


def test_stages_can_go_forwards_skip_and_go_back(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    case_id = new_case(client, client_id).json()["id"]

    for stage in ["meeting_completed", "fact_find", "application", "recommendation"]:
        clock.advance(minutes=1)
        assert move(client, case_id, stage).json()["stage"] == stage

    history = client.get(f"/cases/{case_id}").json()["stage_history"]
    assert [(e["from_stage"], e["to_stage"]) for e in history] == [
        (None, "new_lead"),
        ("new_lead", "meeting_completed"),
        ("meeting_completed", "fact_find"),  # skipped docs_outstanding
        ("fact_find", "application"),  # skipped recommendation
        ("application", "recommendation"),  # went back
    ]


def test_moving_to_the_same_stage_records_nothing(
    client: TestClient, client_id: str
) -> None:
    case_id = new_case(client, client_id).json()["id"]

    move(client, case_id, "new_lead")

    assert len(client.get(f"/cases/{case_id}").json()["stage_history"]) == 1


def test_unknown_stage_is_rejected(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]

    assert move(client, case_id, "approved").status_code == 422


# --- Proc fees ---


def test_actual_fee_only_once_complete(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    case_id = new_case(client, client_id).json()["id"]

    early = client.patch(f"/cases/{case_id}", json={"actual_proc_fee_pence": 99_000})
    move(client, case_id, "complete")
    on_completion = client.patch(
        f"/cases/{case_id}", json={"actual_proc_fee_pence": 99_000}
    )

    assert early.status_code == 409
    assert early.json() == {
        "detail": "The actual proc fee can only be entered once the case is complete."
    }
    assert on_completion.status_code == 200
    assert on_completion.json()["actual_proc_fee_pence"] == 99_000


def test_cannot_leave_complete_with_an_actual_fee(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    case_id = new_case(client, client_id).json()["id"]
    move(client, case_id, "complete")
    client.patch(f"/cases/{case_id}", json={"actual_proc_fee_pence": 99_000})

    response = move(client, case_id, "offered")

    assert response.status_code == 409
    # Once the fee is removed, it can move back.
    client.patch(f"/cases/{case_id}", json={"actual_proc_fee_pence": None})
    assert move(client, case_id, "offered").status_code == 200


# --- Not proceeding ---


def test_mark_not_proceeding_keeps_the_stage(
    client: TestClient, client_id: str, clock: Clock
) -> None:
    case_id = new_case(client, client_id).json()["id"]
    move(client, case_id, "application")

    response = client.post(
        f"/cases/{case_id}/not-proceeding", json={"reason": "declined"}
    )

    data = response.json()
    assert data["not_proceeding_reason"] == "declined"
    assert data["not_proceeding_at"] is not None
    assert data["stage"] == "application"


def test_not_proceeding_case_is_read_only(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]
    client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "withdrawn"})

    edit = client.patch(f"/cases/{case_id}", json={"lender": "Other Bank"})
    stage = move(client, case_id, "offered")
    again = client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "other"})

    for response in (edit, stage, again):
        assert response.status_code == 409
    assert edit.json() == {
        "detail": "This case is marked not proceeding. Reopen it to make changes."
    }
    assert client.get(f"/cases/{case_id}").status_code == 200  # still viewable


def test_reopen_makes_it_active_again(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]
    client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "went_elsewhere"})

    response = client.post(f"/cases/{case_id}/reopen")

    assert response.json()["not_proceeding_reason"] is None
    assert response.json()["not_proceeding_at"] is None
    assert client.patch(f"/cases/{case_id}", json={"lender": "B"}).status_code == 200


def test_reopening_an_active_case_is_refused(
    client: TestClient, client_id: str
) -> None:
    case_id = new_case(client, client_id).json()["id"]

    assert client.post(f"/cases/{case_id}/reopen").status_code == 409


def test_unknown_reason_is_rejected(client: TestClient, client_id: str) -> None:
    case_id = new_case(client, client_id).json()["id"]

    response = client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "bored"})

    assert response.status_code == 422


# --- Login and audit ---


def test_everything_needs_a_login(client: TestClient, clock: Clock) -> None:
    some = uuid.uuid4()
    requests = [
        client.post(f"/clients/{some}/cases", json={"mortgage_type": "ftb"}),
        client.get(f"/clients/{some}/cases"),
        client.get(f"/cases/{some}"),
        client.patch(f"/cases/{some}", json={}),
        client.post(f"/cases/{some}/stage", json={"stage": "complete"}),
        client.post(f"/cases/{some}/not-proceeding", json={"reason": "other"}),
        client.post(f"/cases/{some}/reopen"),
    ]
    assert [r.status_code for r in requests] == [401] * len(requests)


def test_audit_events(
    client: TestClient, client_id: str, db: Session, clock: Clock
) -> None:
    case_id = new_case(client, client_id).json()["id"]
    client.get(f"/clients/{client_id}/cases")
    client.get(f"/cases/{case_id}")
    client.patch(
        f"/cases/{case_id}", json={"lender": "Example Bank", "loan_amount_pence": 1}
    )
    move(client, case_id, "fact_find")
    client.post(f"/cases/{case_id}/not-proceeding", json={"reason": "declined"})
    client.post(f"/cases/{case_id}/reopen")

    events = {e.action: e for e in audit_events(db) if "case" in e.action}
    assert set(events) == {
        "case.created",
        "case_list.viewed",
        "case.viewed",
        "case.updated",
        "case.stage_changed",
        "case.not_proceeding",
        "case.reopened",
    }
    assert events["case.updated"].details == {
        "fields": ["lender", "loan_amount_pence"]  # names only, no values
    }
    assert events["case.stage_changed"].details == {
        "from": "new_lead",
        "to": "fact_find",
    }
    assert events["case.not_proceeding"].details == {"reason": "declined"}
    assert str(events["case_list.viewed"].entity_id) == client_id
