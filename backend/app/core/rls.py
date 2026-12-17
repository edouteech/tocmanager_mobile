from typing import Dict, Iterable, List, Set, Tuple
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine

TENANT_RLS_TABLES = (
    "categories",
    "products",
    "clients",
    "suppliers",
    "ventes",
    "approvisionnements",
    "decaissements",
    "store_settings",
    "magasins",
    "stocks_magasin",
    "product_magasin_availability",
    "audit_logs",
    "stock_transfers",
    "stock_movements",
    "cash_register_sessions",
    "client_payments",
    "supplier_payments",
    "saas_payment_transactions",
    "saas_invoices",
    "edge_nodes",
    "cameras",
    "video_events",
    "clip_requests",
    "video_recordings",
    "uniform_references",
    "employee_face_references",
)


def build_rls_ddl(tables: Iterable[str] = TENANT_RLS_TABLES) -> List[str]:
    """Build idempotent PostgreSQL Row-Level Security statements for tenant tables."""
    statements: List[str] = []
    predicate = (
        "current_setting('app.current_boutique_id', true) IS NOT NULL "
        "AND current_setting('app.current_boutique_id', true) <> '' "
        "AND boutique_id = current_setting('app.current_boutique_id', true)"
    )
    for table in tables:
        statements.extend([
            f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;",
            f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;",
            f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};",
            (
                f"CREATE POLICY tenant_isolation_{table} ON {table} "
                f"USING ({predicate}) WITH CHECK ({predicate});"
            ),
        ])
    return statements


def _tables_needing_rls(conn: Connection, tables: Iterable[str]) -> List[str]:
    """Return tables missing RLS flags or their tenant isolation policy."""
    table_list = list(tables)
    if not table_list:
        return []

    flags_stmt = text(
        "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
        "FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = current_schema() "
        "AND c.relkind IN ('r', 'p') "
        "AND c.relname IN :tables"
    ).bindparams(bindparam("tables", expanding=True))
    rls_flags: Dict[str, Tuple[bool, bool]] = {
        row[0]: (bool(row[1]), bool(row[2]))
        for row in conn.execute(flags_stmt, {"tables": table_list}).fetchall()
    }

    policies_stmt = text(
        "SELECT tablename, policyname "
        "FROM pg_policies "
        "WHERE schemaname = current_schema() "
        "AND tablename IN :tables"
    ).bindparams(bindparam("tables", expanding=True))
    policies_by_table: Dict[str, Set[str]] = {}
    for table_name, policy_name in conn.execute(policies_stmt, {"tables": table_list}).fetchall():
        policies_by_table.setdefault(table_name, set()).add(policy_name)

    missing: List[str] = []
    for table in table_list:
        enabled, forced = rls_flags.get(table, (False, False))
        expected_policy = f"tenant_isolation_{table}"
        if enabled and forced and expected_policy in policies_by_table.get(table, set()):
            continue
        missing.append(table)
    return missing


def apply_postgresql_rls(db_engine: Engine) -> bool:
    """Apply tenant RLS policies when connected to PostgreSQL; no-op on SQLite."""
    if db_engine.dialect.name != "postgresql":
        return False

    target_tables = list(TENANT_RLS_TABLES)
    with db_engine.begin() as conn:
        missing_tables = _tables_needing_rls(conn, target_tables)
        if not missing_tables:
            return True
        for stmt in build_rls_ddl(missing_tables):
            conn.execute(text(stmt))
    return True
