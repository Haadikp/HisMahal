# M14 Operations and hardening

Delivered: audit log viewer (FR-14.1), encrypted nightly and on-demand backups with retention
and a scripted, tested restore (FR-14.2), the notification outbox with a provider interface and
a payment gateway interface (FR-14.3), privacy, terms and cookie notice pages and retention
jobs (FR-14.4). Backend in `backend/modules/operations`, backup service in `deploy/backup`,
screens at `/audit-log`, `/settings/backup`, `/privacy` and `/terms`.

## Audit log (FR-14.1)

- `/audit-log` lists every sign-in and change, newest first, 50 per page. Filters: user
  (username), table, action, record id, date range and note text. Each row opens to show the
  values before and after.
- Who: Super Admin and Mahal Admin (view). Download as CSV needs the `audit_log` export right,
  which only Super Admin has by default. Each download is itself written to the audit log.
- Nobody can change or delete entries: there is no endpoint for it, and a database trigger
  refuses UPDATE and DELETE on `audit_events`, for every role.
- Personal values (names, phone numbers, dates of birth) are written as "(changed)", so the log
  never keeps personal data that an erasure request has removed elsewhere (see M4).

## Backups (FR-14.2)

### How it works

A separate `backup` container (`deploy/backup`, PostgreSQL 18 client and `age`) does the work:

| What | Detail |
| --- | --- |
| When | Every night at `BACKUP_TIME` (India time, default 01:30), and on demand from Settings > Backup (Super Admin only) |
| What | `pg_dump` custom format of the whole database, and a tar of the uploaded files |
| Encryption | `age`, to the public key in `BACKUP_AGE_RECIPIENT`. The private key is **not** on the server |
| Where | The `backups` Docker volume: `daily/`, `weekly/` (Sundays), `monthly/` (1st of the month) |
| Kept | 7 daily, 4 weekly, 12 monthly (`KEEP_DAILY`, `KEEP_WEEKLY`, `KEEP_MONTHLY`) |
| Result | `status/last.json` (last run) and `status/last-ok.json` (last good run), shown on the Backup page |
| Alert | Daily at 09:00, if the last good backup is over 26 hours old, every Super Admin with an email gets one email that day; the Backup page also shows a red warning |

The app container mounts the backup volume **read-only**: it can show backups but cannot change
or delete them, and never holds the database superuser password or a decryption key. It asks
for a backup by writing a file to a small shared `backup_requests` volume.

The backup container connects as the PostgreSQL superuser, because the tables use
`FORCE ROW LEVEL SECURITY`: a dump as the app's own role would not see every row.

### One-time setup

1. On your own computer (not the server), install `age` and make a key pair:
   `age-keygen -o mahal-backup.key`. It prints the public key (`age1...`).
2. Keep `mahal-backup.key` safe in two places (for example two USB drives kept by two office
   bearers). **Without it no backup can be restored.**
3. Put the public key in the server's `.env` as `BACKUP_AGE_RECIPIENT=age1...` and restart:
   `docker compose -f docker-compose.yml -f compose.prod.yml up -d`.
4. Open Settings > Backup as Super Admin and press "Back up now". The page shows the result.

### Copies off the server

The backups are on the same server as the database. A disk failure or a lost server takes both.
Copy the encrypted files somewhere else every day. They are already encrypted, so any storage
works, for example with `rclone` to Google Drive or an S3 bucket:

```sh
# On the server, from cron, after 02:00
docker run --rm -v mahal-manager_backups:/backups:ro -v ~/.config/rclone:/config/rclone \
  rclone/rclone sync /backups remote:mahal-backups
```

This copy is **not** set up by the app; whoever runs the server must set it up and check it.

### Restore

On the server (or a scratch server for the monthly drill), with the private key copied in only
for the restore:

```sh
# 1. Stop the app so nothing writes during the restore.
docker compose stop app worker beat
# 2. Make an empty database (or restore over the old one with RESTORE_CLEAN=1).
docker compose exec backup psql -c "CREATE DATABASE mahal_restored OWNER mahal"
# 3. Copy the key in, restore the database and the files, then delete the key.
docker compose cp mahal-backup.key backup:/tmp/key
docker compose exec -e APP_DB_USER=mahal -e PGDATABASE=mahal_restored backup \
  restore.sh /backups/daily/mahal-YYYYMMDD-HHMMSS.db.age /tmp/key --with-files
docker compose exec backup rm /tmp/key
# 4. Point the app at it (POSTGRES_DB=mahal_restored in .env), start, check.
docker compose up -d && curl -fsS http://localhost:8080/readyz
```

Tables are created as the app's role (`APP_DB_USER`), exactly as before, so no extra grants
are needed. `--with-files` puts the uploaded files back into the files volume.

### What was tested

- A real backup and restore on PostgreSQL 16 with `age` 1.1: row counts, the sum of journal
  debits, 7 RLS policies and 8 triggers matched; uploaded files matched byte for byte; the app
  started against the restored database and its row-level security check passed.
- Retention (keep 3 of 4), a failed run (wrong database: status "failed", last good kept, no
  partial files left).
- CI runs `drill.sh` in the real Docker stack on every push: back up with a throwaway key,
  restore into a scratch database, compare row counts and table ownership.
- `shellcheck` is clean on all scripts.

Targets from the plan: RPO 24 hours (nightly), RTO 4 hours. Do a restore drill every month on a
scratch server with the real key, and write down how long it took.

## Notifications and payments (FR-14.3)

- `core.NotificationOutbox` holds messages to send: channel (email, SMS, WhatsApp), recipient,
  template name and values, and a unique key so the same message is never queued twice.
- A worker (`deliver_outbox`, every minute) sends due messages through the provider set in
  `NOTIFY_PROVIDERS`. Failures retry after 1, 4, 9 and 16 minutes, then stop as "failed".
  Rows are locked while sending, so two workers never send the same message.
- Email works through the configured mail server. **SMS and WhatsApp are not connected**: they
  are logged (last 4 digits only), not sent, until the mahal picks a provider (an Indian SMS
  gateway needs DLT registration of the sender and templates; WhatsApp needs a Business API
  account). A provider is one class with a `send(message)` method.
- Templates used now: "period unlocked" (M1) and "backup overdue" (M14).
- `modules.operations.payments` defines the gateway interface (create an order with an
  idempotency key, verify a webhook signature). No gateway is connected; `NoGateway` refuses.

## Retention (FR-14.4)

`retention_sweep` runs daily at 03:15 India time:

| Data | Kept |
| --- | --- |
| Expired sign-in sessions | Deleted when expired |
| Session history (Profile > Sessions) | 180 days (`RETENTION_SESSION_DAYS`) |
| Sent or failed notifications | 90 days (`RETENTION_OUTBOX_DAYS`) |
| Create-request replay records (idempotency) | 24 hours (hourly job from M0) |
| Audit log, vouchers, journal | Permanently. Financial records; the database refuses deletes |
| Families and members | Until the committee decides, or erased on a member's request (M4) |
| Backups | 12 months at most (monthly tier) |

## Privacy and terms (FR-14.4)

`/privacy` (privacy and cookie notice) and `/terms` are public and linked from the sign-in
page. They show the mahal office's name and contact details from Settings (`GET
/api/v1/public/mahal`, organisation details only). Mahal Manager sets only two cookies, the
session and the CSRF cookie, both needed for it to work, so no cookie choice is shown.

**The texts are drafts.** They follow the Digital Personal Data Protection Act, 2023 in
outline but are not legal advice. A lawyer should review them before launch, and the mahal
should confirm the retention periods above.

## Tests

`backend/modules/operations/tests/test_operations.py` (16 tests): audit filters, permissions,
CSV export audited, no way to delete; backup status, Super Admin-only requests, duplicate
request refused, not-configured answer, stale alert sent once a day and delivered by email;
outbox idempotency, log-only SMS does not leak the number, back-off then stop; retention sweep;
public mahal contact. Screens: `frontend/src/pages/operations/Operations.test.tsx` (8 tests,
including accessibility checks).
