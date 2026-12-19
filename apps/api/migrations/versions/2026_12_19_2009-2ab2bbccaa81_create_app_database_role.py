"""create app database role

The app connects as `casetrack_app`: not a superuser, can't bypass row-level
security, can read and write rows but can't change tables. Migrations still run
as the owner (`casetrack`).

The role is created WITHOUT a login password here (passwords never go in code).
Locally, `app.scripts.set_app_role_login` sets it from DATABASE_URL in .env; in
Azure, Terraform does.

Roles belong to the whole Postgres server, not one database, so downgrade only
removes the permissions and leaves the role in place (other databases on the
same server, like casetrack_test, may still use it).

Revision ID: 2ab2bbccaa81
Revises: 068912347295
Create Date: 2026-12-19 20:09:45.969721

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2ab2bbccaa81"
down_revision: str | Sequence[str] | None = "068912347295"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


APP_ROLE = "casetrack_app"


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN NOSUPERUSER NOBYPASSRLS
                    NOCREATEDB NOCREATEROLE;
            END IF;
        END
        $$;
        """
    )
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    # Rows in every existing table...
    op.execute(
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public "
        f"TO {APP_ROLE}"
    )
    # ...and in every table future migrations create (as the owner).
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}"
    )
    # Except Alembic's own bookkeeping table.
    op.execute(f"REVOKE ALL ON alembic_version FROM {APP_ROLE}")


def downgrade() -> None:
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {APP_ROLE}"
    )
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP_ROLE}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}")
