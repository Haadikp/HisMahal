# M1 Organisation core

Delivered: mahal profile (with logo), sub-committees, financial years, period locks and
document numbering formats. Backend in `backend/modules/organisation`, screens at
`/sub-committees` and `/settings`.

## Rules enforced

| Rule | Where |
| --- | --- |
| Sub-committee names unique (case-insensitive) among active rows; codes unique, 2 to 6 capital letters | DB constraints + API (409/422) |
| A sub-committee in use cannot be deleted, only deactivated; deleted ones can be restored | `services.delete_subcommittee` + usage checks registered by later modules |
| Financial years start on 1st of the configured month (default April), never overlap, exactly one is current, the current one cannot be closed | DB exclusion + partial unique constraints, services |
| A month can be locked per sub-committee; future months cannot be locked; unlocking needs Super Admin, a reason of 10+ characters, is audited and queues an email alert to admins | services + `period_locks` table |
| Entries dated in a locked month or outside an open financial year are refused | `services.period_problem()` for the app, `mm_assert_period_open()` SQL function for M7 triggers |
| Treasurers only see their own sub-committees | scoped queries in the API, plus PostgreSQL row-level security on `sub_committees` and `period_locks` |
| Document numbers are gap-free per sub-committee and year and follow the configured pattern | `services.next_document_number()` |

## Row-level security

`mm_scope_allows(id)` reads `app.subcommittees`, which the scope middleware sets for every API
request: `*` (all), `none`, or a list of ids. An empty value means no web request is active
(migrations, shell, scheduled jobs) and is treated as trusted. Tests prove that even an
unscoped ORM query cannot read or write another sub-committee's rows during a request.

PostgreSQL does not apply RLS to superusers or roles with BYPASSRLS. The app therefore
connects as an ordinary role that owns the database (Docker creates it with
`deploy/postgres/initdb/10-app-role.sh`), and system check `mm.E001` (`manage.py check
--database default`) stops the migrate container and CI if the role could bypass RLS. For a
setup without Docker, create the role yourself with `NOSUPERUSER NOBYPASSRLS`.

## Permissions used (menu code, action)

`settings` view/edit, `sub_committees` view/add/edit/delete, `financial_years`
view/add/edit/approve. Until M2, only superusers pass these checks.
