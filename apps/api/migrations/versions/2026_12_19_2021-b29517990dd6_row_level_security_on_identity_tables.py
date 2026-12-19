"""row level security on identity tables

Each request tells Postgres who it's acting for, with transaction-local
settings `app.firm_id` and `app.adviser_id` (see app/core/firm_context.py).
These policies then hide every row that doesn't belong to that adviser in that
firm. If nothing is set, no rows are visible at all.

Login, sign-up and the per-request session check have to find a row BEFORE we
know whose it is, so three small "front door" functions do just those lookups.
They run as the table owner (SECURITY DEFINER), which isn't subject to RLS, and
return only IDs. Everything else happens under RLS.

Revision ID: b29517990dd6
Revises: 2ab2bbccaa81
Create Date: 2026-12-19 20:21:46.283062

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b29517990dd6"
down_revision: str | Sequence[str] | None = "2ab2bbccaa81"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


APP_ROLE = "casetrack_app"

# Who the current request is acting for. NULLIF turns "not set" (which can be
# an empty string rather than NULL) into NULL, and NULL never equals anything,
# so a request that hasn't set these sees no rows: it fails safe.
CONTEXT_FUNCTIONS = """
CREATE FUNCTION app_current_firm_id() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.firm_id', true), '')::uuid $$;

CREATE FUNCTION app_current_adviser_id() RETURNS uuid
    LANGUAGE sql STABLE
    AS $$ SELECT NULLIF(current_setting('app.adviser_id', true), '')::uuid $$;
"""

# The only lookups that cross firms. Each returns the bare minimum (IDs).
# `SET search_path` stops anyone tricking them with look-alike tables.
FRONT_DOOR_FUNCTIONS = """
CREATE FUNCTION auth_find_session(p_token_hash text)
    RETURNS TABLE (adviser_id uuid, firm_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp
    AS $$
        SELECT s.adviser_id, s.firm_id FROM sessions s
        WHERE s.token_hash = p_token_hash
    $$;

CREATE FUNCTION auth_find_adviser_by_email(p_email text)
    RETURNS TABLE (adviser_id uuid, firm_id uuid)
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp
    AS $$
        SELECT a.id, a.firm_id FROM advisers a WHERE a.email = p_email
    $$;

CREATE FUNCTION auth_find_firm_by_invite_code(p_invite_code text)
    RETURNS uuid
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp
    AS $$
        SELECT f.id FROM firms f WHERE f.invite_code = p_invite_code
    $$;
"""
FRONT_DOORS = [
    "auth_find_session(text)",
    "auth_find_adviser_by_email(text)",
    "auth_find_firm_by_invite_code(text)",
]

# table -> condition a row must meet to be seen or written
POLICIES = {
    "firms": "id = app_current_firm_id()",
    "advisers": "firm_id = app_current_firm_id() AND id = app_current_adviser_id()",
    "sessions": (
        "firm_id = app_current_firm_id() AND adviser_id = app_current_adviser_id()"
    ),
    "recovery_codes": (
        "firm_id = app_current_firm_id() AND adviser_id = app_current_adviser_id()"
    ),
}


def upgrade() -> None:
    op.execute(CONTEXT_FUNCTIONS)
    op.execute(FRONT_DOOR_FUNCTIONS)
    for function in FRONT_DOORS:
        # Functions are callable by everyone by default; only the app may.
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {APP_ROLE}")

    for table, condition in POLICIES.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        # USING: which rows can be read, updated or deleted.
        # WITH CHECK: which rows can be inserted, or updated into.
        op.execute(
            f"CREATE POLICY {table}_isolation ON {table} "
            f"USING ({condition}) WITH CHECK ({condition})"
        )


def downgrade() -> None:
    for table in POLICIES:
        op.execute(f"DROP POLICY {table}_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for function in FRONT_DOORS:
        op.execute(f"DROP FUNCTION {function}")
    op.execute("DROP FUNCTION app_current_adviser_id()")
    op.execute("DROP FUNCTION app_current_firm_id()")
