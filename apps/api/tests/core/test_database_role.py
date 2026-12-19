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


def test_app_role_can_use_every_app_table(connection: Connection) -> None:
    # Catches a new table that the app role wasn't given access to.
    missing = (
        connection.execute(
            text(
                "SELECT c.relname FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' "
                "AND c.relname <> 'alembic_version' "
                "AND NOT has_table_privilege("
                "  'casetrack_app', c.oid, 'SELECT, INSERT, UPDATE, DELETE')"
            )
        )
        .scalars()
        .all()
    )

    assert missing == []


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
