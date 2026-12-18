# Sign-off report: priority modules (M0, M1, M2, M3, M4, M7, M10, M14)

Status on 18 December 2026, branch `build/priority-modules`. Each requirement ID is from the
approved Phase 1-3 document. "Done" means built and covered by automated tests that pass in
CI. It does **not** mean independently reviewed or penetration-tested.

## Summary

| Area | State |
| --- | --- |
| Requirements done | 45 of the 50 functional requirements (FR-0.1 to FR-14.4) in the priority modules |
| Partly done | FR-0.2, FR-4.4, FR-4.5, FR-4.7, FR-7.4 (see below) |
| Not started | None in the priority modules; M5, M6, M8, M9, M11, M12, M13 are not built |
| Automated tests | 263 backend (90% line coverage of `core` and `modules`), 82 frontend (with axe accessibility checks), Docker stack smoke test, backup and restore drill |
| Static checks | ruff, mypy, import-linter, Bandit, pip-audit, ESLint, TypeScript, Prettier, npm audit: clean |

## Partly done

| ID | What is missing |
| --- | --- |
| FR-0.2 | Lists have server search, filters, pagination and CSV export. There is no column chooser, and lists export CSV only; Excel and PDF come from the Reports page. |
| FR-4.4 | Search uses trigram indexes, but the "under 1 second for 50,000 members" target has not been measured. Needs the k6 test with seeded data. |
| FR-4.5 | Family and member lists filter by area and status (and more on Member Search). Age-range and education filters are on Member Search, not on the report lists. |
| FR-4.7 | The member data bundle is JSON; a PDF version is not built. |
| FR-7.4 | The optional "amount locked after 7 days" rule is not applied; edits are limited by period locks (BR-7), as agreed in the M7 notes. |

## Business rules BR-1 to BR-12

All enforced in code and, where marked (DB) in the plan, by the database: balancing trigger,
period triggers, append-only journals, gap-free unique numbers, head and account scope checks,
one-head constraint, restrict-on-delete for masters, Super Admin-only unlock with alert,
sub-committee scope (application filter plus PostgreSQL row-level security), optimistic
locking. Tests: `modules/accounts/tests`, `modules/organisation/tests`,
`modules/families/tests`.

## Non-functional targets: not yet verified

| Target | State |
| --- | --- |
| API p95 under 300 ms, reports under 2 s; 50 users for 10 minutes | **Not tested.** Needs k6 with seeded 50,000 members and 1 million vouchers. |
| LCP 2.5 s, INP 200 ms, CLS 0.1 | **Not measured.** The main script is 600 kB (188 kB compressed), above the size warning. |
| WCAG 2.2 AA | axe passes on every page that has a test. No manual keyboard or screen reader pass yet. |
| Browsers | Playwright tests exist in `e2e/` but do not run in CI yet. No phone check yet. |
| Availability 99.5%, RPO 24 h, RTO 4 h | Health endpoints and nightly backups are in place; restore is scripted and tested in CI. No uptime monitor is set up. Off-server copies are documented but not set up. |
| Security: no high or critical findings | Bandit, pip-audit and npm audit are clean. **No ZAP scan and no penetration test yet.** |

## Before going live

1. Independent penetration test (login, two-step login, sessions, file upload and download,
   every API endpoint, report exports, the backup request).
2. OWASP ZAP baseline scan against a staging server.
3. Load test (k6) at the planned data size; fix anything over target.
4. Lawyer's review of the privacy notice and terms; committee decision on retention periods.
5. Native Malayalam reader to review all labels.
6. Production setup: HTTPS certificate, `.env` secrets, `FIELD_ENCRYPTION_KEY` and the backup
   key pair made and stored safely, off-server backup copy, uptime monitor on `/healthz`,
   an email provider for password resets and alerts.
7. First monthly restore drill on a scratch server with the real backup key.
8. Make the GitHub repository private.

## Where things are

Module notes: `docs/m0-platform.md` to `docs/m14-operations.md`. Backup service:
`deploy/backup`. CI: `.github/workflows/ci.yml`.
