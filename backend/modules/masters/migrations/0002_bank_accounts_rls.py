"""Row-level security: a bank account is visible only inside its sub-committee's scope."""

from django.db import migrations

from core.db import rls_sql

FORWARD, REVERSE = rls_sql("bank_accounts")


class Migration(migrations.Migration):
    dependencies = [("masters", "0001_initial"), ("organisation", "0002_rls_and_period_guard")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
