"""SQL snippets shared by migrations."""


def rls_sql(table: str, column: str = "sub_committee_id") -> tuple[str, str]:
    """Row-level security on `table`, allowing rows whose `column` is in the request's scope
    (see mm_scope_allows in organisation migration 0002). Returns (forward, reverse) SQL."""
    forward = f"""
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
CREATE POLICY {table}_scope ON {table}
    USING (mm_scope_allows({column})) WITH CHECK (mm_scope_allows({column}));
"""
    reverse = f"""
DROP POLICY IF EXISTS {table}_scope ON {table};
ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
"""
    return forward, reverse
