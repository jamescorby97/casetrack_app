"""The app runs as `casetrack_app`, which has only the powers it needs.

Row-level security means nothing if the app could bypass it, so these check
the role itself, as configured by the migrations.
"""

import pytest
from fastapi import FastAPI
from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import DbSession
from tests.conftest import make_client


def test_requests_run_as_the_app_role(
    session_factory: sessionmaker[Session],
) -> None:
    app = FastAPI()

    @app.get("/whoami")
    def whoami(db: DbSession) -> dict[str, str]:
        return {"user": db.execute(text("SELECT current_user")).scalar_one()}

    client = make_client(app, session_factory)

    assert client.get("/whoami").json() == {"user": "casetrack_app"}


def test_app_role_is_not_a_superuser_and_cannot_bypass_rls(
    connection: Connection,
) -> None:
    role = connection.execute(
        text(
            "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
            "FROM pg_roles WHERE rolname = 'casetrack_app'"
        )
    ).one()

    assert role == (False, False, False, False)


# Tables where the app role deliberately has fewer rights than usual.
RESTRICTED_TABLES = {
    "alembic_version": set(),  # Alembic's bookkeeping: no access at all
    "audit_events": {"INSERT"},  # append-only, and unreadable by the app
    "case_notes": {"SELECT", "INSERT"},  # fixed once written
}
ALL_ROW_RIGHTS = {"SELECT", "INSERT", "UPDATE", "DELETE"}


def app_role_rights(connection: Connection) -> dict[str, set[str]]:
    """Each table's row rights for casetrack_app, checked one right at a time.

    (has_table_privilege with a comma-separated list is true if ANY of them is
    held, so each is checked separately.)
    """
    rows = connection.execute(
        text(
            "SELECT c.relname, r.privilege FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE']) "
            "  AS r(privilege) "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' "
            "AND has_table_privilege('casetrack_app', c.oid, r.privilege)"
        )
    ).all()
    tables = connection.execute(
        text(
            "SELECT c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r'"
        )
    ).scalars()
    rights: dict[str, set[str]] = {table: set() for table in tables}
    for table, privilege in rows:
        rights[table].add(privilege)
    return rights


def test_app_role_has_exactly_the_rights_each_table_needs(
    connection: Connection,
) -> None:
    # Catches a new table the app role can't use, and a restricted table
    # (like the audit log) that has been given too much.
    rights = app_role_rights(connection)

    expected = {table: RESTRICTED_TABLES.get(table, ALL_ROW_RIGHTS) for table in rights}
    assert rights == expected


def test_app_role_cannot_create_tables(connection: Connection) -> None:
    with (
        pytest.raises(ProgrammingError, match="permission denied"),
        connection.begin_nested(),
    ):
        connection.execute(text("CREATE TABLE sneaky (id int)"))


def test_app_role_cannot_change_tables(connection: Connection) -> None:
    with (
        pytest.raises(ProgrammingError, match="must be owner"),
        connection.begin_nested(),
    ):
        connection.execute(text("ALTER TABLE advisers ADD COLUMN sneaky int"))


def test_app_role_cannot_touch_migration_history(connection: Connection) -> None:
    with (
        pytest.raises(ProgrammingError, match="permission denied"),
        connection.begin_nested(),
    ):
        connection.execute(text("SELECT * FROM alembic_version"))
