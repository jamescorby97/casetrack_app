"""Local development only: let the app user log in, with the password from .env.

The migration creates `casetrack_app` without a password (passwords never go in
code). This reads the user and password from DATABASE_URL and sets them, using
the owner connection (MIGRATION_DATABASE_URL). Run from apps/api after
`alembic upgrade head`, and again whenever you change the password:

    uv run python -m app.scripts.set_app_role_login

In Azure, Terraform sets this instead; never run this script there.
"""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings, migration_url

APP_ROLE = "casetrack_app"


def main(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    app_url = make_url(settings.database_url)
    if app_url.username != APP_ROLE:
        print(f"DATABASE_URL must connect as {APP_ROLE}. Nothing changed.")
        return 1
    if not app_url.password:
        print("DATABASE_URL has no password. Nothing changed.")
        return 1

    # hide_parameters: never print the password if something goes wrong.
    engine = create_engine(migration_url(settings), hide_parameters=True)
    with engine.begin() as conn:
        # ALTER ROLE can't take query parameters, so let Postgres quote the
        # name and password safely with format(%I, %L).
        statement = conn.execute(
            text(
                "SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', "
                "CAST(:role AS text), CAST(:password AS text))"
            ),
            {"role": APP_ROLE, "password": str(app_url.password)},
        ).scalar_one()
        conn.execute(text(statement))
    engine.dispose()
    print(f"{APP_ROLE} can now log in with the password from DATABASE_URL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
