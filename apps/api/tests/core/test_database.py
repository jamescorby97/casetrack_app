"""Tests for the per-request transaction in app.core.database.get_db.

These use a small throwaway app and table (not the real models), so they test
only the transaction behaviour: commit on success, roll back on error, and a
failed commit must return an error, never a false success.
"""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.core.database import DbSession
from tests.conftest import make_client


class _TestBase(DeclarativeBase):
    pass


class Item(_TestBase):
    __tablename__ = "test_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


app = FastAPI()


@app.post("/items/{item_id}")
def create_item(item_id: int, db: DbSession) -> dict[str, int]:
    db.add(Item(id=item_id, name="example"))
    return {"id": item_id}


@app.post("/items/{item_id}/then-fail")
def create_item_then_fail(item_id: int, db: DbSession) -> None:
    db.add(Item(id=item_id, name="example"))
    db.flush()
    raise RuntimeError("something went wrong after saving")


@pytest.fixture
def items_client(
    connection: Connection, session_factory: sessionmaker[Session]
) -> Iterator[TestClient]:
    # Created inside the test transaction, so it disappears on rollback. The
    # app role can't create tables, so briefly switch back to the owner.
    connection.execute(text("RESET ROLE"))
    _TestBase.metadata.create_all(connection)
    connection.execute(text("GRANT ALL ON test_items TO casetrack_app"))
    connection.execute(text("SET LOCAL ROLE casetrack_app"))
    yield make_client(app, session_factory)
    app.dependency_overrides.clear()


def _item_ids(db: Session) -> list[int]:
    return list(db.scalars(select(Item.id).order_by(Item.id)))


def test_successful_request_commits(items_client: TestClient, db: Session) -> None:
    response = items_client.post("/items/1")

    assert response.status_code == 200
    assert _item_ids(db) == [1]


def test_error_in_request_rolls_back(items_client: TestClient, db: Session) -> None:
    with pytest.raises(RuntimeError):
        items_client.post("/items/1/then-fail")

    assert _item_ids(db) == []


def test_failed_commit_returns_error_not_success(
    items_client: TestClient, db: Session
) -> None:
    db.add(Item(id=1, name="existing"))
    db.commit()

    # The duplicate id is only sent to the database at commit time, after the
    # endpoint has returned. The client must see an error, not a 200.
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/items/1")

    assert response.status_code == 500
    assert _item_ids(db) == [1]


def test_app_engine_hides_query_values_in_errors() -> None:
    # Logs may contain IDs only. Without this, a failing query's error message
    # would include values such as client names or password hashes.
    from app.core.database import get_engine

    assert get_engine().hide_parameters is True
