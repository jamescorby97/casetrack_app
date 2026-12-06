"""Shared test setup.

Tests run against a real Postgres database, `casetrack_test`, in the same
Docker container as the dev database. Each test runs inside a transaction that
is rolled back at the end, so tests never see each other's data and need no
clean-up. The app's own commits become savepoints inside that transaction.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_session_factory
from app.main import app as main_app

TEST_DB_NAME = "casetrack_test"


def _test_database_url() -> str:
    """TEST_DATABASE_URL if set, otherwise DATABASE_URL pointed at casetrack_test."""
    if explicit_url := os.environ.get("TEST_DATABASE_URL"):
        return explicit_url
    test_url = make_url(get_settings().database_url).set(database=TEST_DB_NAME)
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
    """One engine for the whole test run, with a fresh schema."""
    url = _test_database_url()
    _create_database_if_missing(url)
    engine = create_engine(url)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """A connection with an open transaction, rolled back after the test."""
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


def make_client(app: FastAPI, session_factory: sessionmaker[Session]) -> TestClient:
    """A TestClient whose requests use the test transaction."""
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    return TestClient(app)


@pytest.fixture
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """The real app, talking to the test database."""
    yield make_client(main_app, session_factory)
    main_app.dependency_overrides.clear()
