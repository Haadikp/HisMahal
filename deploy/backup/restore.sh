#!/bin/sh
# Restore a backup made by backup.sh (FR-14.2). Run it on the server, or on a scratch server
# for the monthly restore drill.
#
#   restore.sh <path/to/mahal-STAMP.db.age> <age-identity-file> [--with-files]
#
# The identity file is the PRIVATE age key kept off the server; copy it in only for the restore
# and delete it afterwards. The target database ($PGDATABASE) must exist and be EMPTY, or you
# must pass RESTORE_CLEAN=1 to drop existing objects first. Connect as the database superuser
# (PGUSER=postgres) and set APP_DB_USER to the app's role: objects are created as that role, so
# the app owns its tables again exactly as before.
set -eu

DB_FILE="${1:?usage: restore.sh <file.db.age> <identity> [--with-files]}"
IDENTITY="${2:?give the age identity (private key) file}"
WITH_FILES="${3:-}"
FILES_DIR="${FILE_STORAGE_ROOT:-/var/lib/mahal/files}"
: "${PGHOST:?}" "${PGDATABASE:?}" "${PGUSER:?}"
: "${APP_DB_USER:?set APP_DB_USER, the role the app connects as (e.g. mahal)}"

CLEAN=""
[ "${RESTORE_CLEAN:-0}" = "1" ] && CLEAN="--clean --if-exists"

echo "Restoring $DB_FILE into database $PGDATABASE on $PGHOST ..."
# shellcheck disable=SC2086
age -d -i "$IDENTITY" "$DB_FILE" | pg_restore --no-owner --no-privileges --role="$APP_DB_USER" --exit-on-error $CLEAN \
  -d "$PGDATABASE"

if [ "$WITH_FILES" = "--with-files" ]; then
  FILES_ARCHIVE="${DB_FILE%.db.age}.files.age"
  [ -f "$FILES_ARCHIVE" ] || { echo "No file archive next to the database backup." >&2; exit 1; }
  mkdir -p "$FILES_DIR"
  age -d -i "$IDENTITY" "$FILES_ARCHIVE" | tar -C "$FILES_DIR" --no-overwrite-dir -xf -
  echo "Files restored to $FILES_DIR"
fi
echo "Restore finished. Start the app and check /readyz, then sign in and open the dashboard."
