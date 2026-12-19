"""The safety checks in the local-only script that sets the app role's password.

The success path changes a real, server-wide role, so it's checked by hand
(and by every test above, which log in as that role), not here.
"""

import pytest

from app.core.config import Settings
from app.scripts import set_app_role_login


def settings_with(database_url: str) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=database_url,
        migration_database_url="postgresql+psycopg://owner:pw@localhost/db",
    )


def test_refuses_a_url_for_any_other_user(capsys: pytest.CaptureFixture[str]) -> None:
    # Guards against accidentally changing the owner's password.
    settings = settings_with("postgresql+psycopg://casetrack:pw@localhost/db")

    assert set_app_role_login.main(settings) == 1
    assert "must connect as casetrack_app" in capsys.readouterr().out


def test_refuses_a_url_without_a_password(capsys: pytest.CaptureFixture[str]) -> None:
    settings = settings_with("postgresql+psycopg://casetrack_app@localhost/db")

    assert set_app_role_login.main(settings) == 1
    assert "has no password" in capsys.readouterr().out
