# Go-live checklist

Work through this list in order. Items marked **Hadi** need a person, an account or a decision;
the rest are scripted in this repository. Tick each box in a copy of this file or in the
project tracker, with the date and who did it.

## 1. Decisions and reviews (before anything is live)

- [ ] **Hadi:** make the GitHub repository private (Settings, General, Danger Zone, Change
      visibility). Until then anyone can read the code, the deploy files and the threat model.
- [ ] **Hadi:** lawyer reviews the privacy notice and terms pages (`/privacy`, `/terms`) for the
      DPDP Act, 2023. Apply their changes before go-live.
- [ ] **Hadi:** committee decides retention periods (audit log, deleted records, backups) and
      whether to switch on the voucher amount lock (Settings, Mahal profile, "Lock voucher
      amounts"; off by default, 7 days is the value in FR-7.4).
- [ ] **Hadi:** a native Malayalam reader checks every label in
      `frontend/src/i18n/locales/ml.json` (new in this round: the amount-lock setting, Excel
      export and PDF download labels).
- [ ] **Hadi:** book an independent penetration test (login, two-step login, sessions, file
      upload and download, every API endpoint, report exports, backup requests). Fix every high
      or critical finding before go-live.

## 2. Accounts and services to set up (Hadi)

- [ ] A server: Ubuntu 24.04, 2 vCPU, 4 GB RAM, 60 GB SSD, in India for latency. A second,
      smaller one for staging (load test, ZAP, restore drills).
- [ ] A domain name and DNS A record for the live and staging servers.
- [ ] An email provider (SMTP) for password resets and alerts, with SPF and DKIM set up for the
      sending domain. Fill `MAIL_*` and `DEFAULT_FROM_EMAIL` in `.env`.
- [ ] Off-site backup storage: an S3-compatible bucket (Backblaze B2, Cloudflare R2, Wasabi or
      AWS S3) in a different company or region from the server. Turn on versioning or object
      lock, and make an access key that can only write to that bucket.
- [ ] An uptime monitor (for example UptimeRobot or Better Stack) on
      `https://<domain>/healthz` every 5 minutes, alerting two committee members.
- [ ] Optional: a Sentry project for error reports (`SENTRY_DSN`).
- [ ] SMS, WhatsApp and online payments are hooks only (`modules/operations/notify.py`,
      `payments.py`). Pick providers only when the committee wants those features; nothing
      depends on them for go-live.

## 3. Secrets (made off the server, stored safely)

- [ ] `DJANGO_SECRET_KEY`: `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
- [ ] `POSTGRES_PASSWORD` and `POSTGRES_ADMIN_PASSWORD`: two different long random values.
- [ ] `FIELD_ENCRYPTION_KEY`:
      `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
      **Back it up with the backup key.** Without it, two-step login secrets and bank account
      numbers in a restored backup cannot be read.
- [ ] Backup key pair, made on a laptop, not the server: `age-keygen -o mahal-backup.key`.
      Put only the public key (`age1...`) in `BACKUP_AGE_RECIPIENT`. Keep `mahal-backup.key`
      on two USB drives held by two office bearers, plus a printed copy in the mahal safe.
- [ ] Off-site storage key (`RCLONE_CONFIG_OFFSITE_ACCESS_KEY_ID` and `..._SECRET_ACCESS_KEY`).
- [ ] On the server: `chmod 600 .env`. Never commit `.env` (once the CI security scans are on, CI fails if a secret is committed).

## 4. Server setup

Follow "Production deployment" in the README, then:

- [ ] `.env` from `.env.example` with `DJANGO_SETTINGS_MODULE=config.settings.prod`,
      `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>`, `MAHAL_DOMAIN`,
      `FRONTEND_BASE_URL=https://<domain>`, `MAIL_BACKEND=smtp` and the secrets above.
- [ ] Off-site copy in `.env`, for example for Backblaze B2's S3 endpoint:

      OFFSITE_REMOTE=offsite:mahal-backups
      RCLONE_CONFIG_OFFSITE_TYPE=s3
      RCLONE_CONFIG_OFFSITE_PROVIDER=Other
      RCLONE_CONFIG_OFFSITE_ENDPOINT=https://s3.<region>.backblazeb2.com
      RCLONE_CONFIG_OFFSITE_REGION=<region>
      RCLONE_CONFIG_OFFSITE_ACCESS_KEY_ID=...
      RCLONE_CONFIG_OFFSITE_SECRET_ACCESS_KEY=...

      (Cloudflare R2: `PROVIDER=Cloudflare`, `ENDPOINT=https://<account>.r2.cloudflarestorage.com`.)
- [ ] HTTPS certificate with certbot and the renewal deploy hook (README step 4).
- [ ] `docker compose -f docker-compose.yml -f compose.prod.yml up -d --build`.
- [ ] `docker compose exec app python manage.py check --deploy --fail-level WARNING` is clean.
- [ ] `curl -fsS https://<domain>/readyz` answers ok.
- [ ] Create the first Super Admin (`docker compose exec app python manage.py createsuperuser`),
      sign in, set up two-step login, fill the mahal profile, sub-committees and financial year.

## 5. Backups

- [ ] Ask for a backup from the Backup page. Its status says "Backup completed and copied
      off-site". `status/last.json` shows `"offsite":"ok"`.
- [ ] The two files (`daily/mahal-<stamp>.db.age` and `.files.age`) are in the bucket.
- [ ] Restore drill on the staging server with the **real** private key:
      download the latest `.db.age` from the bucket, then
      `docker compose exec backup restore.sh /backups/daily/<file> /path/to/mahal-backup.key`
      into a scratch database (see `deploy/backup/restore.sh`). Sign in and spot-check a family
      and a voucher. Repeat monthly; write the date in the operations log.

## 6. Load test and security scan (on staging, never the live server)

- [ ] Seed staging at the planned size:
      `docker compose exec app python manage.py seed_loadtest --yes-this-is-a-scratch-database
      --families 12500 --members-per-family 4 --vouchers 100000`
      (about 50,000 members; 1 million vouchers is an overnight run, add `--vouchers 1000000`).
- [ ] Make a staging-only user that sees all sub-committees and signs in with a password alone.
- [ ] Run k6 from a laptop or a small VM (not the server itself):
      `k6 run -e BASE_URL=https://staging.<domain> -e USERNAME=loadtest -e PASSWORD=... loadtest/mahal.js`.
      Thresholds: API p95 under 300 ms, member search p95 under 1 s, reports p95 under 2 s, fewer
      than 1% errors, 50 users for 10 minutes. Note the results in `docs/signoff-priority-modules.md`.
- [ ] Note: the login rate limits (5 failures per account, 20 per address in 15 minutes) only
      count failures, so a correct password in k6 does not trip them.
- [ ] **Hadi:** switch on the CI security scans: copy `deploy/ci/ci.yml` over
      `.github/workflows/ci.yml` (steps in `deploy/ci/README.md`). CI then runs a passive ZAP
      baseline scan and a gitleaks secret scan on every push.
- [ ] ZAP against staging over HTTPS as well:
      `docker run --rm -v "$PWD:/zap/wrk" ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t https://staging.<domain>/ -r zap.html`.
      Fix every FAIL; review every WARN.
- [ ] Lighthouse on the login page and the dashboard on a mid-range phone profile (LCP 2.5 s,
      INP 200 ms, CLS 0.1).
- [ ] Manual keyboard-only pass and one screen-reader pass (NVDA) through login, family entry
      and an income voucher (WCAG 2.2 AA).

## 7. Launch day

- [ ] Take and download a manual backup before importing real data.
- [ ] Import or enter the opening data; check opening balances against the paper books.
- [ ] Create user accounts with the least access each person needs; everyone sets up two-step
      login on first sign-in.
- [ ] Uptime monitor is green; a test alert reached both people.
- [ ] Agree who watches the Backup page each week, and who to call if the site is down.

## After go-live

- Weekly: Backup page shows a recent good backup copied off-site.
- Monthly: restore drill on staging; review the audit log for unusual exports or unlocks.
- On every upgrade: backup first, then `git pull` and `up -d --build`; roll back by checking out
  the previous tag and restoring the pre-upgrade backup if a migration changed data.
