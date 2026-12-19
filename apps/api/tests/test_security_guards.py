"""Guards that catch security mistakes in FUTURE changes.

They inspect the real database built by the migrations:
- every table has row-level security (unless listed below with a reason);
- policies on tables with firm_id / adviser_id actually check those;
- the only cross-firm "front door" functions are the three agreed ones.

Each guard also has a self-test that adds a deliberately bad table or function
and checks the guard notices, so a guard can't quietly stop working.
"""

from sqlalchemy import Connection, text

# Tables allowed WITHOUT row-level security. Each needs a reason. Anything
# holding firm or client data must never be added here.
TABLES_WITHOUT_RLS = {
    "alembic_version": "Alembic's own bookkeeping; the app role can't read it.",
}

# The only functions allowed to bypass row-level security. Adding one means
# opening a new cross-firm door: discuss first (see CLAUDE.md).
ALLOWED_FRONT_DOORS = {
    "auth_find_adviser_by_email",
    "auth_find_firm_by_invite_code",
    "auth_find_session",
}


def tables_without_rls(conn: Connection) -> set[str]:
    return set(
        conn.execute(
            text(
                "SELECT c.relname FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' "
                "AND NOT c.relrowsecurity"
            )
        ).scalars()
    ) - set(TABLES_WITHOUT_RLS)


def tables_whose_policies_skip(conn: Connection, column: str, check: str) -> set[str]:
    """Tables with this column where no policy calls the matching check."""
    return set(
        conn.execute(
            text(
                "SELECT c.table_name FROM information_schema.columns c "
                "WHERE c.table_schema = 'public' AND c.column_name = :column "
                "AND NOT EXISTS ("
                "  SELECT 1 FROM pg_policies p "
                "  WHERE p.schemaname = 'public' AND p.tablename = c.table_name "
                "  AND p.qual LIKE '%' || :check || '%' "
                "  AND p.with_check LIKE '%' || :check || '%')"
            ),
            {"column": column, "check": check},
        ).scalars()
    )


def front_door_functions(conn: Connection) -> set[str]:
    return set(
        conn.execute(
            text(
                "SELECT p.proname FROM pg_proc p "
                "JOIN pg_namespace n ON n.oid = p.pronamespace "
                "WHERE n.nspname = 'public' AND p.prosecdef"
            )
        ).scalars()
    )


# --- The guards ---


def test_every_table_has_row_level_security(owner_connection: Connection) -> None:
    assert tables_without_rls(owner_connection) == set(), (
        "Enable row-level security on these tables (see the identity RLS "
        "migration), or add them to TABLES_WITHOUT_RLS with a reason."
    )


def test_tables_with_firm_id_check_the_current_firm(
    owner_connection: Connection,
) -> None:
    assert (
        tables_whose_policies_skip(owner_connection, "firm_id", "app_current_firm_id")
        == set()
    )


def test_tables_with_adviser_id_check_the_current_adviser(
    owner_connection: Connection,
) -> None:
    assert (
        tables_whose_policies_skip(
            owner_connection, "adviser_id", "app_current_adviser_id"
        )
        == set()
    )


def test_only_the_agreed_front_doors_exist(owner_connection: Connection) -> None:
    assert front_door_functions(owner_connection) == ALLOWED_FRONT_DOORS


# --- Self-tests: each guard notices a deliberate mistake ---


def test_guard_notices_a_table_without_rls(owner_connection: Connection) -> None:
    owner_connection.execute(text("CREATE TABLE forgot_rls (firm_id uuid)"))

    assert tables_without_rls(owner_connection) == {"forgot_rls"}


def test_guard_notices_a_policy_that_ignores_the_firm(
    owner_connection: Connection,
) -> None:
    owner_connection.execute(
        text(
            "CREATE TABLE weak_policy (firm_id uuid, adviser_id uuid);"
            "ALTER TABLE weak_policy ENABLE ROW LEVEL SECURITY;"
            "CREATE POLICY weak ON weak_policy USING (true) WITH CHECK (true);"
        )
    )

    assert "weak_policy" in tables_whose_policies_skip(
        owner_connection, "firm_id", "app_current_firm_id"
    )
    assert "weak_policy" in tables_whose_policies_skip(
        owner_connection, "adviser_id", "app_current_adviser_id"
    )


def test_guard_notices_a_new_front_door(owner_connection: Connection) -> None:
    owner_connection.execute(
        text(
            "CREATE FUNCTION sneaky_lookup() RETURNS int "
            "LANGUAGE sql SECURITY DEFINER AS $$ SELECT 1 $$"
        )
    )

    assert "sneaky_lookup" in front_door_functions(owner_connection)
