#!/bin/sh
# Restore drill: back up now with a throwaway key, restore into a scratch database, compare.
# Used by CI; on a real server use your real key with restore.sh on a scratch server instead.
#   drill.sh   (inside the backup container; APP_DB_USER defaults to mahal)
set -eu
APP_DB_USER="${APP_DB_USER:-mahal}"
SCRATCH="drill_$(date +%s)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"; psql -qc "DROP DATABASE IF EXISTS $SCRATCH" >/dev/null 2>&1 || true' EXIT

age-keygen -o "$WORK/key" 2>"$WORK/pub"
BACKUP_AGE_RECIPIENT="$(grep -o 'age1.*' "$WORK/pub")"
export BACKUP_AGE_RECIPIENT
backup.sh manual drill
grep -q '"status":"ok"' "${BACKUP_DIR:-/backups}/status/last.json"
latest="$(grep -o '"database":"[^"]*"' "${BACKUP_DIR:-/backups}/status/last.json" | cut -d'"' -f4)"

psql -qc "CREATE DATABASE $SCRATCH OWNER $APP_DB_USER"
APP_DB_USER="$APP_DB_USER" PGDATABASE="$SCRATCH" restore.sh "${BACKUP_DIR:-/backups}/daily/$latest" "$WORK/key"

for t in menus roles users audit_events journal_lines; do
  a="$(psql -Atc "SELECT count(*) FROM $t")"
  b="$(psql -d "$SCRATCH" -Atc "SELECT count(*) FROM $t")"
  [ "$a" = "$b" ] || { echo "drill failed: $t has $a rows, restored $b" >&2; exit 1; }
done
owner="$(psql -d "$SCRATCH" -Atc "SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = 'vouchers'")"
[ "$owner" = "$APP_DB_USER" ] || { echo "drill failed: tables owned by $owner" >&2; exit 1; }
echo "drill ok: $latest restored and matches"
