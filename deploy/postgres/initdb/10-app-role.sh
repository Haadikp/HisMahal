#!/bin/sh
# Runs once, when the database volume is first created.
# The app connects as an ordinary role (not a superuser, no BYPASSRLS) that owns the database,
# so PostgreSQL row-level security applies to every query it makes.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_user="$APP_DB_USER" -v app_password="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE :"app_user" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'app_password';
SELECT format('ALTER DATABASE %I OWNER TO %I', current_database(), :'app_user') \gexec
ALTER SCHEMA public OWNER TO :"app_user";
SQL
