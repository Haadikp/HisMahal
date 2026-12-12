"""System checks. Run with `manage.py check --database default` (CI and the migrate container)."""

from django.core.checks import Error, Tags, register
from django.db import connections


@register(Tags.database)
def database_role_respects_rls(app_configs=None, databases=None, **kwargs):
    """Row-level security does not apply to superusers or roles with BYPASSRLS, which would
    silently remove the second layer of sub-committee isolation."""
    errors = []
    for alias in databases or []:
        conn = connections[alias]
        if conn.vendor != "postgresql":
            continue
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
            )
            row = cursor.fetchone()
        if row and (row[0] or row[1]):
            errors.append(
                Error(
                    "The database role is a superuser or has BYPASSRLS, so row-level "
                    "security is not enforced.",
                    hint="Connect as an ordinary role that owns the database "
                    "(see deploy/postgres/initdb).",
                    id="mm.E001",
                )
            )
    return errors
