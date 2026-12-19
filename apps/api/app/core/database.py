from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.firm_context import clear_context

# Predictable names for indexes and constraints, so Alembic migrations are stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent class for every SQLAlchemy model."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        # Errors would otherwise include query values (client names, figures,
        # password hashes) in logs. Logs may contain IDs only.
        hide_parameters=True,
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


SessionFactory = Annotated[sessionmaker[Session], Depends(get_session_factory)]


def get_db(session_factory: SessionFactory) -> Iterator[Session]:
    """One session and one transaction per request.

    Commits if the request succeeds, rolls back if it raises.
    The factory is a dependency so tests can point it at the test database.
    """
    with session_factory.begin() as session:
        # Every request starts acting for nobody, until the session check
        # says who it is (see app/core/firm_context.py).
        clear_context(session)
        yield session


# Use this in routes: `def endpoint(db: DbSession)`.
# scope="function" makes the commit happen before the response is sent,
# so a failed commit returns an error instead of a false success.
DbSession = Annotated[Session, Depends(get_db, scope="function")]
