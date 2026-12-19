"""Checks that the Alembic migrations are healthy.

These run against the real test database. Each test uses the `connection`
fixture, so anything a migration changes is rolled back afterwards (Postgres
can roll back table changes too).
"""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.core.database import Base
from tests.conftest import ALEMBIC_INI, alembic_config


def test_there_is_only_one_migration_head() -> None:
    # Two heads happen when two branches each add a migration. Alembic then
    # can't tell which order to run them in, so deploys would fail.
    script = ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))

    assert len(script.get_heads()) <= 1


def test_models_match_migrations(owner_connection: Connection) -> None:
    # The test database was built from the migrations. If a model was changed
    # without a matching migration, this lists the differences.
    differences = compare_metadata(
        MigrationContext.configure(owner_connection), Base.metadata
    )

    assert differences == [], (
        "Models and migrations differ. Run "
        '`uv run alembic revision --autogenerate -m "..."` and review the result.'
    )


def test_migrations_downgrade_and_upgrade_again(owner_connection: Connection) -> None:
    # Proves every migration can be rolled back, which a bad release may need.
    config = alembic_config(owner_connection)

    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_alembic_ini_has_no_database_url() -> None:
    # The URL (with its password) must come from Settings, never this file.
    assert "sqlalchemy.url" not in Path(ALEMBIC_INI).read_text().replace(
        "no sqlalchemy.url here", ""
    )
