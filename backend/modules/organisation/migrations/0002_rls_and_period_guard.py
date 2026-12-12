"""Database-level guards: sub-committee row-level security and the open-period check.

mm_scope_allows(id): true when the request's scope (app.subcommittees) includes the id.
An empty setting means no web request is active (migrations, shell, scheduled jobs).
mm_assert_period_open(sc, date): raises if the date is in a locked month or outside an open
financial year. Accounting triggers (M7) call it so the rule holds even if app code is bypassed.
"""

from django.db import migrations

SQL = r"""
CREATE OR REPLACE FUNCTION mm_scope_allows(sc bigint) RETURNS boolean
LANGUAGE plpgsql STABLE AS $$
DECLARE
    s text := coalesce(current_setting('app.subcommittees', true), '');
BEGIN
    IF s = '' OR s = '*' THEN
        RETURN true;
    END IF;
    IF s = 'none' OR sc IS NULL THEN
        RETURN false;
    END IF;
    RETURN sc = ANY (string_to_array(s, ',')::bigint[]);
END;
$$;

CREATE OR REPLACE FUNCTION mm_assert_period_open(sc bigint, d date) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM financial_years fy
        WHERE d BETWEEN fy.start_date AND fy.end_date AND NOT fy.is_closed
    ) THEN
        RAISE EXCEPTION 'MM_PERIOD_CLOSED: % is not in an open financial year', d
            USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (
        SELECT 1 FROM period_locks pl
        WHERE pl.sub_committee_id = sc AND pl.month = date_trunc('month', d)::date
    ) THEN
        RAISE EXCEPTION 'MM_PERIOD_LOCKED: % is locked for sub-committee %', to_char(d, 'YYYY-MM'), sc
            USING ERRCODE = 'check_violation';
    END IF;
END;
$$;

ALTER TABLE sub_committees ENABLE ROW LEVEL SECURITY;
ALTER TABLE sub_committees FORCE ROW LEVEL SECURITY;
CREATE POLICY sub_committees_scope ON sub_committees
    USING (mm_scope_allows(id)) WITH CHECK (mm_scope_allows(id));

ALTER TABLE period_locks ENABLE ROW LEVEL SECURITY;
ALTER TABLE period_locks FORCE ROW LEVEL SECURITY;
CREATE POLICY period_locks_scope ON period_locks
    USING (mm_scope_allows(sub_committee_id)) WITH CHECK (mm_scope_allows(sub_committee_id));
"""

REVERSE = r"""
DROP POLICY IF EXISTS period_locks_scope ON period_locks;
ALTER TABLE period_locks NO FORCE ROW LEVEL SECURITY;
ALTER TABLE period_locks DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS sub_committees_scope ON sub_committees;
ALTER TABLE sub_committees NO FORCE ROW LEVEL SECURITY;
ALTER TABLE sub_committees DISABLE ROW LEVEL SECURITY;
DROP FUNCTION IF EXISTS mm_assert_period_open(bigint, date);
DROP FUNCTION IF EXISTS mm_scope_allows(bigint);
"""


def seed_numbering(apps, schema_editor):
    NumberingFormat = apps.get_model("organisation", "NumberingFormat")
    defaults = {
        "income": "{SC}/{FY}/INC/{SEQ:4}",
        "expense": "{SC}/{FY}/EXP/{SEQ:4}",
        "receipt": "{SC}/{FY}/RCT/{SEQ:5}",
        "certificate": "CERT/{FY}/{SEQ:4}",
        "family": "F{SEQ:5}",
    }
    for doc_type, pattern in defaults.items():
        NumberingFormat.objects.get_or_create(doc_type=doc_type, defaults={"pattern": pattern})


class Migration(migrations.Migration):
    dependencies = [("organisation", "0001_initial")]
    operations = [
        migrations.RunSQL(SQL, REVERSE),
        migrations.RunPython(seed_numbering, migrations.RunPython.noop),
    ]
