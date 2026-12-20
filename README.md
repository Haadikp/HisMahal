# Mahal Manager

A web-based management system for a Muslim mahal (mosque community): families and members,
sub-committees, accounts, contributions, certificates, burial records and reports.
Internal, login-only tool. Built as a modular monolith.

> Status: priority modules M0, M1, M2, M3, M4, M7, M10 and M14 built and tested. Go-live
> preparation is in progress: see `docs/signoff-priority-modules.md` for what is done and
> `docs/go-live.md` for the launch checklist. Module notes are in `docs/`.

## Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.13, Django 6.1, Django Ninja (OpenAPI at `/api/v1/docs`, admins only) |
| Database | PostgreSQL 18 (16+ works for development) |
| Jobs and cache | Celery + Valkey/Redis |
| Frontend | React 19, TypeScript 6, Vite 8, Tailwind CSS 4, Radix UI, TanStack Router and Query, i18next (English, Malayalam) |
| Serving | nginx + gunicorn in Docker Compose, Let's Encrypt TLS |
| Quality | Ruff, mypy, import-linter, Bandit, pip-audit, ESLint (with jsx-a11y), Prettier, pytest, Vitest, axe |

## Repository layout

```
backend/            Django project
  config/           settings (base, dev, test, prod), urls, API, celery
  core/             M0 platform services: errors, pagination, audit, files, numbering,
                    scoping, idempotency, health, logging
  modules/          one package per feature module (identity, organisation, ...)
frontend/           React single-page app (src/components, src/lib, src/pages, src/i18n)
deploy/nginx/       nginx configs (HTTP for local, HTTPS for production)
e2e/                Playwright end-to-end tests
docs/               design notes and decisions
```

## Run locally without Docker

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16+, Redis or Valkey.

```bash
# 1. Database (once)
createuser -P mahal            # choose a password
createdb -O mahal mahal

# 2. Backend
cd backend
cp ../.env.example .env        # set DJANGO_SECRET_KEY, POSTGRES_PASSWORD, POSTGRES_HOST=localhost,
                               # REDIS_URL=redis://localhost:6379/0, FILE_STORAGE_ROOT=./var/files
uv sync
uv run python manage.py migrate
uv run python manage.py createsuperuser   # the first Super Admin; sign in at the web app
uv run python manage.py runserver      # http://localhost:8000/healthz

# 3. Frontend (second terminal)
cd frontend
npm install
npm run dev                            # http://localhost:5173 (proxies /api to :8000)
```

On Windows, run the same commands in PowerShell; use `copy` instead of `cp`.

## Run with Docker

```bash
cp .env.example .env           # fill in DJANGO_SECRET_KEY, POSTGRES_PASSWORD, POSTGRES_ADMIN_PASSWORD
docker compose up --build -d
docker compose exec app python manage.py createsuperuser   # first Super Admin
# open http://localhost:8080 ; health: http://localhost:8080/healthz and /readyz
```

## Tests and checks

```bash
cd backend
uv run pytest --cov            # unit and integration tests (needs PostgreSQL)
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run lint-imports
uv run bandit -c pyproject.toml -r . -q && uv run pip-audit

cd ../frontend
npm run lint && npm run format:check && npm run typecheck && npm test && npm run build
```

CI (`.github/workflows/ci.yml`) runs all of the above on every push, plus a Docker build and
smoke test of the whole stack.

## Production deployment (Ubuntu 24.04 VPS)

1. Server: 2 vCPU, 4 GB RAM, 60 GB SSD. Create a sudo user, disable password SSH login
   (`PasswordAuthentication no`), enable the firewall: `ufw allow 22,80,443/tcp && ufw enable`.
2. Install Docker Engine and the compose plugin from Docker's apt repository.
3. Clone this repository to `/opt/mahal-manager` and create `.env` from `.env.example` with:
   `DJANGO_SETTINGS_MODULE=config.settings.prod`, a 64-character `DJANGO_SECRET_KEY`,
   a strong `POSTGRES_PASSWORD`, `DJANGO_ALLOWED_HOSTS=<your domain>`,
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://<your domain>` and `MAHAL_DOMAIN=<your domain>`.
   Set `chmod 600 .env`.
4. Get the first certificate (point DNS to the server first):
   `sudo certbot certonly --standalone -d <your domain>` (then renewals use the webroot
   `/var/www/certbot`; add `--deploy-hook "docker compose -f /opt/mahal-manager/docker-compose.yml -f /opt/mahal-manager/compose.prod.yml exec web nginx -s reload"`).
5. Start: `docker compose -f docker-compose.yml -f compose.prod.yml up -d --build`.
6. Check: `curl -fsS https://<your domain>/readyz`.

Nightly encrypted backups, the off-site copy and restore drills are described in
`deploy/backup/backup.sh` and `docs/go-live.md`. **Before go-live, work through
`docs/go-live.md`.** Take a backup from the Backup page before every upgrade.

### Upgrade and rollback

```bash
git pull && docker compose -f docker-compose.yml -f compose.prod.yml up -d --build
# rollback: git checkout <previous tag> and run the same command; restore the dump taken
# before the upgrade if a migration changed data.
```

## Security notes

- Secrets only in `.env` (never committed). Production settings refuse to start with a weak
  secret key or an open `ALLOWED_HOSTS`.
- Security headers (CSP, HSTS, frame-ancestors, nosniff, Referrer-Policy, Permissions-Policy)
  are set by both Django and nginx. All pages are `noindex`.
- Uploaded files are checked by content, stored outside the web root, and only served after a
  permission check via nginx `X-Accel-Redirect`.
- The audit log table is append-only at database level.
- This is not a claim that the system is secure: see the threat model, and arrange an
  independent penetration test before go-live.

## Design documents

- Stack and module plan: https://claude.ai/artifact/KbMfBwiwqnSAFcVf9DwN83
- Phase 1 to 3 plan (requirements, permission matrix, schema, API, threat model):
  https://claude.ai/artifact/E43wzdxjAKU1HQWWh4DoT7
