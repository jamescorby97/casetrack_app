"""The fake data script: local stack only, one adviser's empty account only,
and data that follows every case rule (it goes through the real services)."""

import itertools
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.modules.cases import service as cases
from app.modules.cases.models import NotProceedingReason, Stage
from app.modules.cases.service import PipelineInclude
from app.modules.clients import service as clients
from app.modules.identity import service as identity
from app.modules.identity.models import Adviser, Firm
from app.modules.identity.service import SessionContext
from app.scripts import fake_data
from app.scripts.fake_data import ALLOW_VALUE, ALLOW_VARIABLE, LENDERS, make_plan
from tests import factories

NOW = datetime(2027, 3, 10, 12, 0, tzinfo=UTC)
ALLOWED = {ALLOW_VARIABLE: ALLOW_VALUE}
EVERYTHING = set(PipelineInclude)


@pytest.fixture
def firm(db: Session) -> Firm:
    return factories.make_firm(db)


@pytest.fixture
def adviser(db: Session, firm: Firm) -> Adviser:
    adviser = factories.make_adviser(db, firm, email="sam@example.com")
    db.flush()
    return adviser


def run(
    session_factory: sessionmaker[Session],
    environ: dict[str, str] = ALLOWED,
    email: str = "sam@example.com",
) -> int:
    return fake_data.main([email], session_factory, environ, NOW)


def acting_as(db: Session, adviser: Adviser) -> SessionContext:
    user = identity.act_as_adviser(db, email=adviser.email)
    assert user is not None
    return user


# --- Where it may run ---


@pytest.mark.parametrize("environ", [{}, {ALLOW_VARIABLE: "yes"}])
def test_refuses_outside_the_local_stack(
    db: Session,
    session_factory: sessionmaker[Session],
    adviser: Adviser,
    environ: dict[str, str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(session_factory, environ) == 1
    assert "Nothing changed" in capsys.readouterr().out
    assert clients.list_clients(db, user=acting_as(db, adviser), now=NOW) == []


def test_refuses_an_unknown_email(
    session_factory: sessionmaker[Session], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(session_factory, email="nobody@example.com") == 1
    assert "No adviser with that email" in capsys.readouterr().out


def test_refuses_an_account_that_already_has_clients(
    db: Session,
    session_factory: sessionmaker[Session],
    adviser: Adviser,
    capsys: pytest.CaptureFixture[str],
) -> None:
    factories.make_client(db, adviser)
    db.flush()

    assert run(session_factory) == 1
    assert "already has clients" in capsys.readouterr().out
    assert len(clients.list_clients(db, user=acting_as(db, adviser), now=NOW)) == 1


def test_a_second_run_adds_nothing(
    db: Session, session_factory: sessionmaker[Session], adviser: Adviser
) -> None:
    assert run(session_factory) == 0
    assert run(session_factory) == 1
    assert len(clients.list_clients(db, user=acting_as(db, adviser), now=NOW)) == 20


# --- What it adds ---


def test_fills_the_account_with_the_planned_mix(
    db: Session,
    session_factory: sessionmaker[Session],
    adviser: Adviser,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(session_factory) == 0
    output = capsys.readouterr().out
    assert str(adviser.id) in output
    assert "@" not in output  # IDs and counts only, never personal details

    user = acting_as(db, adviser)
    every_client = clients.list_clients(db, user=user, now=NOW)
    every_case = [
        r.case for r in cases.list_pipeline(db, user=user, include=EVERYTHING, now=NOW)
    ]
    assert len(every_client) == 20
    assert len(every_case) == 24

    complete = [c for c in every_case if c.stage == Stage.COMPLETE]
    assert len(complete) == 7
    assert all(c.actual_proc_fee_pence is not None for c in complete)
    # The actual fee can only be entered once complete.
    assert all(c.actual_proc_fee_pence is None for c in every_case if c not in complete)

    fell_through = [c for c in every_case if c.not_proceeding_reason is not None]
    assert len(fell_through) == 4
    assert {c.not_proceeding_reason for c in fell_through} == set(NotProceedingReason)
    assert all(c.stage != Stage.COMPLETE for c in fell_through)

    active = cases.list_pipeline(db, user=user, include=set(), now=NOW)
    assert len(active) == 13
    assert {r.case.stage for r in active} == set(Stage) - {Stage.COMPLETE}

    due = cases.needs_action(db, user=user, now=NOW)
    assert [days for _, days in due.due] == [9, 4, 2, 1, 0, 0]
    assert len(due.no_next_contact) == 2

    references = [c.client_reference for c in every_client if c.client_reference]
    assert len(references) == len(set(references))
    assert all(r.startswith("CLA") for r in references)
    # Four clients came back for a second case.
    per_client = [
        sum(c.client_id == client.id for c in every_case) for client in every_client
    ]
    assert sorted(per_client) == [1] * 16 + [2] * 4


def test_every_case_has_a_believable_history(
    db: Session, session_factory: sessionmaker[Session], adviser: Adviser
) -> None:
    assert run(session_factory) == 0
    user = acting_as(db, adviser)

    for row in cases.list_pipeline(db, user=user, include=EVERYTHING, now=NOW):
        detail = cases.view_case(db, user=user, case_id=row.case.id, now=NOW)
        history = detail.stage_history
        client = clients.view_client(
            db, user=user, client_id=row.case.client_id, now=NOW
        )

        assert client.created_at <= detail.case.created_at
        # Starts as a new lead when created, and every move follows on.
        assert (history[0].from_stage, history[0].to_stage) == (None, Stage.NEW_LEAD)
        assert history[0].changed_at == detail.case.created_at
        for before, after in itertools.pairwise(history):
            assert after.from_stage == before.to_stage
            assert after.changed_at > before.changed_at
        assert history[-1].to_stage == detail.case.stage
        # All in the past.
        assert history[-1].changed_at < NOW
        assert all(detail.case.created_at < n.created_at < NOW for n in detail.notes)
        if detail.case.not_proceeding_at is not None:
            assert history[-1].changed_at < detail.case.not_proceeding_at < NOW


def test_another_adviser_sees_none_of_it(
    db: Session, session_factory: sessionmaker[Session], firm: Firm, adviser: Adviser
) -> None:
    colleague = factories.make_adviser(db, firm, email="colleague@example.com")
    stranger = factories.make_adviser(
        db, factories.make_firm(db), email="stranger@example.com"
    )
    db.flush()

    assert run(session_factory) == 0

    for other in (colleague, stranger):
        user = acting_as(db, other)
        assert clients.list_clients(db, user=user, now=NOW) == []
        assert cases.list_pipeline(db, user=user, include=EVERYTHING, now=NOW) == []
        due = cases.needs_action(db, user=user, now=NOW)
        assert (due.due, due.no_next_contact) == ([], [])


# --- The plan itself (no database) ---


def test_the_plan_is_the_same_every_time() -> None:
    assert make_plan(NOW) == make_plan(NOW)
    assert make_plan(NOW, seed=1) != make_plan(NOW)


@pytest.mark.parametrize("seed", range(50))  # cheap: no database
def test_the_plan_uses_only_fake_contact_details_and_lenders(seed: int) -> None:
    for client in make_plan(NOW, seed):
        applicants = [client.details.first_applicant, client.details.second_applicant]
        for applicant in filter(None, applicants):
            assert applicant.email is not None
            assert applicant.email.endswith("@example.com")
            assert applicant.phone is None or applicant.phone.startswith("07700 900")
        if client.details.second_applicant:
            assert (
                client.details.second_applicant.first_name
                != client.details.first_applicant.first_name
            )
        for case in client.cases:
            assert case.details.lender is None or case.details.lender in LENDERS
