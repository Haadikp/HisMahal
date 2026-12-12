from django.db import connection

from core.checks import database_role_respects_rls


def test_test_database_role_cannot_bypass_rls(db):
    # The suite runs as an ordinary role, so the RLS tests are meaningful.
    assert database_role_respects_rls(databases=["default"]) == []
    with connection.cursor() as cursor:
        cursor.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        assert cursor.fetchone() == (False,)
