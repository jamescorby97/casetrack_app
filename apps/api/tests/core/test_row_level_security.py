"""Postgres itself keeps firms and advisers apart (row-level security).

These query the tables directly, with NO filtering in our code, to prove the
database refuses on its own. Setup: two firms; firm A has two advisers.
"""

import hashlib
from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import DbSession
from app.core.firm_context import clear_context, set_context
from app.modules.identity.models import Adviser, AdviserSession, Firm, RecoveryCode
from tests.conftest import make_client
from tests.factories import act_as, as_owner, make_adviser, make_firm


@dataclass
class World:
    firm_a: Firm
    firm_b: Firm
    alice: Adviser  # firm A
    andy: Adviser  # firm A, Alice's colleague
    bella: Adviser  # firm B


@pytest.fixture
def world(db: Session) -> World:
    firm_a, firm_b = make_firm(db, name="Firm A"), make_firm(db, name="Firm B")
    w = World(
        firm_a=firm_a,
        firm_b=firm_b,
        alice=make_adviser(db, firm_a, email="alice@example.com"),
        andy=make_adviser(db, firm_a, email="andy@example.com"),
        bella=make_adviser(db, firm_b, email="bella@example.com"),
    )
    # A session and a recovery code each, so every protected table has rows
    # belonging to every adviser.
    for adviser in (w.alice, w.andy, w.bella):
        act_as(db, adviser)
        db.add(
            AdviserSession(
                token_hash=sha256(f"token-{adviser.email}"),
                adviser_id=adviser.id,
                firm_id=adviser.firm_id,
                created_at=func.now(),
                last_seen_at=func.now(),
                expires_at=func.now(),
            )
        )
        db.add(
            RecoveryCode(
                adviser_id=adviser.id,
                firm_id=adviser.firm_id,
                code_hash=sha256(f"code-{adviser.email}"),
                created_at=func.now(),
            )
        )
        db.flush()
    db.expunge_all()  # forget loaded objects: every check below asks the database
    return w


def test_world_really_has_rows_in_every_table(db: Session, world: World) -> None:
    # Guards the tests below: "sees nothing" only means something if there
    # is something to see.
    with as_owner(db):
        for model in (Firm, Adviser, AdviserSession, RecoveryCode):
            assert visible(db, model) >= 2, model


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def visible(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- Reading ---


def test_acting_for_nobody_sees_nothing(db: Session, world: World) -> None:
    clear_context(db)

    for model in (Firm, Adviser, AdviserSession, RecoveryCode):
        assert visible(db, model) == 0


def test_adviser_sees_only_their_own_firm(db: Session, world: World) -> None:
    act_as(db, world.alice)

    assert db.scalars(select(Firm.id)).all() == [world.firm_a.id]


def test_adviser_sees_only_themselves_not_colleagues(db: Session, world: World) -> None:
    act_as(db, world.alice)

    assert db.scalars(select(Adviser.id)).all() == [world.alice.id]


def test_adviser_sees_only_their_own_sessions_and_recovery_codes(
    db: Session, world: World
) -> None:
    act_as(db, world.alice)

    assert set(db.scalars(select(AdviserSession.adviser_id))) == {world.alice.id}
    assert set(db.scalars(select(RecoveryCode.adviser_id))) == {world.alice.id}


def test_looking_up_another_adviser_by_id_finds_nothing(
    db: Session, world: World
) -> None:
    act_as(db, world.alice)

    assert db.get(Adviser, world.bella.id) is None
    assert db.get(Adviser, world.andy.id) is None
    assert db.get(Firm, world.firm_b.id) is None


def test_a_firm_on_its_own_sees_no_advisers(db: Session, world: World) -> None:
    # Firm set but no adviser: adviser-owned rows stay hidden.
    set_context(db, firm_id=world.firm_a.id, adviser_id=None)

    assert visible(db, Adviser) == 0


def test_mismatched_firm_and_adviser_sees_nothing(db: Session, world: World) -> None:
    # Bella's id with firm A's id: both must match, so nothing is visible.
    set_context(db, firm_id=world.firm_a.id, adviser_id=world.bella.id)

    assert visible(db, Adviser) == 0
    assert db.scalars(select(Firm.id)).all() == [world.firm_a.id]


# --- Writing ---


def test_cannot_change_another_advisers_row(db: Session, world: World) -> None:
    act_as(db, world.alice)

    result = db.execute(
        update(Adviser).where(Adviser.id == world.bella.id).values(full_name="Hacked")
    )

    assert result.rowcount == 0  # type: ignore[attr-defined]
    act_as(db, world.bella)
    assert db.get(Adviser, world.bella.id).full_name != "Hacked"  # type: ignore[union-attr]


def test_cannot_create_rows_for_another_firm(db: Session, world: World) -> None:
    act_as(db, world.alice)
    db.add(
        Adviser(
            firm_id=world.firm_b.id,
            email="sneaky@example.com",
            full_name="Sneaky",
            password_hash="x",
        )
    )

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.flush()


def test_plain_insert_for_another_firm_is_refused(db: Session, world: World) -> None:
    # A plain INSERT (no RETURNING) is only stopped by the policy's WITH CHECK,
    # so this checks that part on its own.
    act_as(db, world.alice)

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.execute(
            text(
                "INSERT INTO advisers (id, firm_id, email, full_name, password_hash) "
                "VALUES (gen_random_uuid(), :firm, 'sneaky@example.com', 'S', 'x')"
            ),
            {"firm": world.firm_b.id},
        )


def test_cannot_move_own_row_into_another_firm(db: Session, world: World) -> None:
    act_as(db, world.alice)

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.execute(
            update(Adviser)
            .where(Adviser.id == world.alice.id)
            .values(firm_id=world.firm_b.id)
        )


# --- Each request starts as nobody ---


def test_a_request_without_a_login_sees_nothing(
    db: Session, world: World, session_factory: sessionmaker[Session]
) -> None:
    # The test was acting as Bella; a new request must not inherit that.
    act_as(db, world.bella)
    app = FastAPI()

    @app.get("/count")
    def count(db: DbSession) -> dict[str, int]:
        return {"advisers": visible(db, Adviser), "firms": visible(db, Firm)}

    response = make_client(app, session_factory).get("/count")

    assert response.json() == {"advisers": 0, "firms": 0}


# --- The front doors ---


def test_front_doors_return_only_ids(db: Session, world: World) -> None:
    clear_context(db)

    row = db.execute(
        text("SELECT * FROM auth_find_adviser_by_email('bella@example.com')")
    ).one()

    assert row._asdict() == {"adviser_id": world.bella.id, "firm_id": world.firm_b.id}


def test_front_door_finds_session_owner(db: Session, world: World) -> None:
    clear_context(db)

    row = db.execute(
        text("SELECT * FROM auth_find_session(:h)"),
        {"h": sha256("token-bella@example.com")},
    ).one()

    assert row._asdict() == {"adviser_id": world.bella.id, "firm_id": world.firm_b.id}


def test_front_door_finds_firm_by_invite_code(db: Session, world: World) -> None:
    act_as(db, world.bella)
    code = db.get(Firm, world.firm_b.id).invite_code  # type: ignore[union-attr]
    clear_context(db)

    firm_id = db.scalar(text("SELECT auth_find_firm_by_invite_code(:c)"), {"c": code})

    assert firm_id == world.firm_b.id


def test_front_doors_are_not_open_to_everyone(db: Session) -> None:
    # Only the app role may call them, not every database user (PUBLIC).
    for function in (
        "auth_find_session(text)",
        "auth_find_adviser_by_email(text)",
        "auth_find_firm_by_invite_code(text)",
    ):
        public_can_call = db.scalar(
            text(
                "SELECT bool_or(acl.privilege_type = 'EXECUTE' AND acl.grantee = 0) "
                "FROM pg_proc p, aclexplode(p.proacl) acl "
                "WHERE p.oid = CAST(:f AS regprocedure)"
            ),
            {"f": function},
        )
        assert public_can_call is False, function
