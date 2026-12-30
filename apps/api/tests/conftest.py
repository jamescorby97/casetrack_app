"""Shared test setup.

Tests run against a real Postgres database, `casetrack_test`, in the same
Docker container as the dev database. Each test runs inside a transaction that
is rolled back at the end, so tests never see each other's data and need no
clean-up. The app's own commits become savepoints inside that transaction.
"""

import os

# A fixed key used only by tests, set before any app code reads settings.
# (Your real key lives in .env and is never committed.)
os.environ.setdefault(
    "TOTP_ENCRYPTION_KEY", "dGVzdC1vbmx5LWtleS1ub3QtZm9yLXJlYWwtdXNlLTA="
)
# Tests check the production cookie settings, whatever your local .env says
# (you may set COOKIE_SECURE=false there to use /docs over http).
os.environ["COOKIE_SECURE"] = "true"

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.main import API_PREFIX
from app.main import app as main_app

TEST_DB_NAME = "casetrack_test"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def alembic_config(connection: Connection) -> Config:
    """Alembic config that runs migrations on the given connection."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["connection"] = connection
    config.attributes["configure_logger"] = False
    return config


APP_ROLE = "casetrack_app"


def _test_database_url() -> str:
    """The OWNER's connection to the test database, used to build it.

    TEST_DATABASE_URL if set, otherwise MIGRATION_DATABASE_URL pointed at
    casetrack_test. Tests themselves then switch to the app role.
    """
    if explicit_url := os.environ.get("TEST_DATABASE_URL"):
        return explicit_url
    settings = get_settings()
    owner_url = settings.migration_database_url or settings.database_url
    test_url = make_url(owner_url).set(database=TEST_DB_NAME)
    return test_url.render_as_string(hide_password=False)


def _create_database_if_missing(url: str) -> None:
    db_name = make_url(url).database
    admin_url = make_url(url).set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": db_name}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    admin_engine.dispose()


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """One engine for the whole test run.

    The test database is wiped and rebuilt by running the real migrations, so
    every test run also proves the migrations work from an empty database.
    """
    url = _test_database_url()
    db_name = make_url(url).database or ""
    if not db_name.endswith("_test"):
        # This fixture wipes the database. Refuse anything that isn't clearly a
        # test database, in case TEST_DATABASE_URL is ever set by mistake.
        pytest.exit(f"Refusing to run tests against database {db_name!r}", returncode=1)
    _create_database_if_missing(url)
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
        command.upgrade(alembic_config(conn), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """A connection with an open transaction, rolled back after the test.

    Everything in the test runs as the app role (casetrack_app), exactly like
    the real app: no superuser powers, and row-level security applies.
    """
    with engine.connect() as conn:
        transaction = conn.begin()
        conn.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
        yield conn
        transaction.rollback()


@pytest.fixture
def owner_connection(engine: Engine) -> Iterator[Connection]:
    """Like `connection`, but as the owner. Only for tests of migrations and
    database setup; never for testing app behaviour."""
    with engine.connect() as conn:
        transaction = conn.begin()
        yield conn
        transaction.rollback()


@pytest.fixture
def session_factory(connection: Connection) -> sessionmaker[Session]:
    """Sessions bound to the test transaction; their commits become savepoints."""
    return sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """A session for setting up and checking data directly in a test."""
    with session_factory() as session:
        yield session


def make_client(
    app: FastAPI, session_factory: sessionmaker[Session], *, prefix: str = ""
) -> TestClient:
    """A TestClient whose requests use the test transaction.

    Uses https so the Secure session cookie is sent back, as in a real browser.
    Paths are relative to `prefix`: with "/api", get("/cases") asks for /api/cases.
    """
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    return TestClient(app, base_url=f"https://testserver{prefix}")


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """The real app, talking to the test database."""
    yield make_client(main_app, session_factory, prefix=API_PREFIX)
    main_app.dependency_overrides.clear()


class Clock:
    """A clock the test controls. `clock.now` is what the app sees as "now"."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock(client: TestClient) -> Clock:
    """Freezes the app's clock at a fixed time; move it with clock.advance()."""
    test_clock = Clock(datetime(2027, 1, 4, 9, 0, tzinfo=UTC))
    main_app.dependency_overrides[utcnow] = lambda: test_clock.now
    return test_clock


def use_session_token(client: TestClient, token: str) -> None:
    """Make the client send exactly this session token, like a browser with
    only that cookie. (cookies.set alone would add a second cookie.)"""
    client.cookies.clear()
    client.cookies.set("casetrack_session", token)
