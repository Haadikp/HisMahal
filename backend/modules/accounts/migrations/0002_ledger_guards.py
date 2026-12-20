"""Database guards for the books, so the rules hold even if application code is bypassed.

- BR-1: every journal entry balances (sum of debits = sum of credits, at least two lines),
  checked by a DEFERRED constraint trigger at commit.
- BR-2: entries and vouchers can only be dated in an open financial year and an unlocked month
  of their sub-committee (mm_assert_period_open from organisation 0002). A voucher's date,
  amount, head or account can only change while both the old and new months are open.
- BR-3: journal entries and lines are append-only (no UPDATE or DELETE); vouchers are never
  deleted.
- Journal lines must carry their entry's sub-committee and date.
- Row-level security on vouchers, journal_entries, journal_lines and ledger_accounts.
"""

from django.db import migrations

from core.db import rls_sql

FORWARD = r"""
CREATE OR REPLACE FUNCTION mm_journal_balanced() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    eid bigint := COALESCE(NEW.entry_id, OLD.entry_id);
    dr numeric;
    cr numeric;
    n integer;
BEGIN
    SELECT COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0), COUNT(*)
      INTO dr, cr, n FROM journal_lines WHERE entry_id = eid;
    IF n < 2 OR dr <> cr THEN
        RAISE EXCEPTION 'MM_UNBALANCED: journal entry % has % lines, debit % credit %', eid, n, dr, cr
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER journal_lines_balanced
    AFTER INSERT ON journal_lines
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION mm_journal_balanced();

CREATE OR REPLACE FUNCTION mm_journal_line_matches_entry() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    e journal_entries%ROWTYPE;
BEGIN
    SELECT * INTO e FROM journal_entries WHERE id = NEW.entry_id;
    IF e.sub_committee_id <> NEW.sub_committee_id OR e.entry_date <> NEW.entry_date THEN
        RAISE EXCEPTION 'MM_LINE_MISMATCH: line does not match its journal entry'
            USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM ledger_accounts la
        WHERE la.id = NEW.ledger_account_id AND la.sub_committee_id = NEW.sub_committee_id
    ) THEN
        RAISE EXCEPTION 'MM_LEDGER_SCOPE: ledger account belongs to another sub-committee'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER journal_lines_match_entry
    BEFORE INSERT ON journal_lines
    FOR EACH ROW EXECUTE FUNCTION mm_journal_line_matches_entry();

CREATE OR REPLACE FUNCTION mm_journal_entry_period() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM mm_assert_period_open(NEW.sub_committee_id, NEW.entry_date);
    RETURN NEW;
END;
$$;

CREATE TRIGGER journal_entries_period
    BEFORE INSERT ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION mm_journal_entry_period();

CREATE OR REPLACE FUNCTION mm_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'MM_APPEND_ONLY: % rows cannot be changed or deleted', TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$$;

CREATE TRIGGER journal_entries_append_only
    BEFORE UPDATE OR DELETE ON journal_entries
    FOR EACH ROW EXECUTE FUNCTION mm_append_only();
CREATE TRIGGER journal_lines_append_only
    BEFORE UPDATE OR DELETE ON journal_lines
    FOR EACH ROW EXECUTE FUNCTION mm_append_only();
CREATE TRIGGER vouchers_no_delete
    BEFORE DELETE ON vouchers
    FOR EACH ROW EXECUTE FUNCTION mm_append_only();

CREATE OR REPLACE FUNCTION mm_voucher_period() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM mm_assert_period_open(NEW.sub_committee_id, NEW.voucher_date);
    ELSIF NEW.voucher_date IS DISTINCT FROM OLD.voucher_date
       OR NEW.amount IS DISTINCT FROM OLD.amount
       OR NEW.head_id IS DISTINCT FROM OLD.head_id
       OR NEW.bank_account_id IS DISTINCT FROM OLD.bank_account_id
       OR NEW.mode IS DISTINCT FROM OLD.mode THEN
        PERFORM mm_assert_period_open(OLD.sub_committee_id, OLD.voucher_date);
        PERFORM mm_assert_period_open(NEW.sub_committee_id, NEW.voucher_date);
    END IF;
    IF TG_OP = 'UPDATE' AND (
        NEW.sub_committee_id <> OLD.sub_committee_id
        OR NEW.voucher_no <> OLD.voucher_no
        OR NEW.voucher_type <> OLD.voucher_type
        OR NEW.financial_year_id <> OLD.financial_year_id
        OR (OLD.status = 'cancelled' AND NEW.status <> 'cancelled')
    ) THEN
        RAISE EXCEPTION 'MM_VOUCHER_FIXED: number, type, year and sub-committee cannot change, '
            'and a cancelled voucher stays cancelled'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER vouchers_period
    BEFORE INSERT OR UPDATE ON vouchers
    FOR EACH ROW EXECUTE FUNCTION mm_voucher_period();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS vouchers_period ON vouchers;
DROP FUNCTION IF EXISTS mm_voucher_period();
DROP TRIGGER IF EXISTS vouchers_no_delete ON vouchers;
DROP TRIGGER IF EXISTS journal_lines_append_only ON journal_lines;
DROP TRIGGER IF EXISTS journal_entries_append_only ON journal_entries;
DROP FUNCTION IF EXISTS mm_append_only();
DROP TRIGGER IF EXISTS journal_entries_period ON journal_entries;
DROP FUNCTION IF EXISTS mm_journal_entry_period();
DROP TRIGGER IF EXISTS journal_lines_match_entry ON journal_lines;
DROP FUNCTION IF EXISTS mm_journal_line_matches_entry();
DROP TRIGGER IF EXISTS journal_lines_balanced ON journal_lines;
DROP FUNCTION IF EXISTS mm_journal_balanced();
"""

_rls = [rls_sql(t) for t in ("vouchers", "journal_entries", "journal_lines", "ledger_accounts")]


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("organisation", "0002_rls_and_period_guard"),
    ]

    operations = [
        migrations.RunSQL(FORWARD, REVERSE),
        *[migrations.RunSQL(f, r) for f, r in _rls],
    ]
