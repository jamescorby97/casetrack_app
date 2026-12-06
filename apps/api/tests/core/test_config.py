from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def no_database_url_in_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # Make sure a real DATABASE_URL in the shell can't leak into these tests.
    monkeypatch.delenv("DATABASE_URL", raising=False)


def test_reads_database_url_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=postgresql+psycopg://u:p@localhost/db\n")

    settings = Settings(_env_file=env_file)  # type: ignore[call-arg]

    assert settings.database_url == "postgresql+psycopg://u:p@localhost/db"


def test_environment_variable_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.database_url == "postgresql+psycopg://u:p@localhost/db"


def test_missing_database_url_fails_without_revealing_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_PASSWORD=super-secret-value\n")

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=env_file)  # type: ignore[call-arg]

    assert "database_url" in str(error.value)
    assert "super-secret-value" not in str(error.value)
