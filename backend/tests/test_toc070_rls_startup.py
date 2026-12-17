from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from app.core.rls import TENANT_RLS_TABLES, apply_postgresql_rls


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakePostgreSQLConnection:
    def __init__(self, flags_rows, policy_rows):
        self.flags_rows = flags_rows
        self.policy_rows = policy_rows
        self.executed_sql = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.executed_sql.append(sql)
        if "FROM pg_class" in sql:
            return _FakeResult(self.flags_rows)
        if "FROM pg_policies" in sql:
            return _FakeResult(self.policy_rows)
        return _FakeResult([])


class _FakePostgreSQLEngine:
    def __init__(self, conn):
        self.dialect = SimpleNamespace(name="postgresql")
        self._conn = conn

    @contextmanager
    def begin(self):
        yield self._conn


def test_apply_postgresql_rls_skips_ddl_when_already_configured():
    flags_rows = [(table, True, True) for table in TENANT_RLS_TABLES]
    policy_rows = [(table, f"tenant_isolation_{table}") for table in TENANT_RLS_TABLES]
    conn = _FakePostgreSQLConnection(flags_rows, policy_rows)
    engine = _FakePostgreSQLEngine(conn)

    assert apply_postgresql_rls(engine) is True
    ddl_queries = [
        sql for sql in conn.executed_sql
        if sql.startswith(("ALTER TABLE", "DROP POLICY", "CREATE POLICY"))
    ]
    assert ddl_queries == []


def test_apply_postgresql_rls_only_runs_ddl_for_missing_tables():
    missing_flag_table = TENANT_RLS_TABLES[0]
    missing_policy_table = TENANT_RLS_TABLES[1]

    flags_rows = [
        (table, True, table != missing_flag_table)
        for table in TENANT_RLS_TABLES
    ]
    policy_rows = [
        (table, f"tenant_isolation_{table}")
        for table in TENANT_RLS_TABLES
        if table != missing_policy_table
    ]
    conn = _FakePostgreSQLConnection(flags_rows, policy_rows)
    engine = _FakePostgreSQLEngine(conn)

    assert apply_postgresql_rls(engine) is True
    ddl_queries = [
        sql for sql in conn.executed_sql
        if sql.startswith(("ALTER TABLE", "DROP POLICY", "CREATE POLICY"))
    ]
    assert any(missing_flag_table in sql for sql in ddl_queries)
    assert any(missing_policy_table in sql for sql in ddl_queries)
    for untouched_table in TENANT_RLS_TABLES[2:]:
        assert not any(untouched_table in sql for sql in ddl_queries)


def test_backend_dockerfile_healthcheck_start_period():
    dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
    content = dockerfile.read_text(encoding="utf-8")
    assert "--start-period=90s" in content
