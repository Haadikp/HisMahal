#!/bin/sh
# Encrypted backup of the database and uploaded files (FR-14.2).
#
#   backup.sh nightly|manual [request-id]
#
# Writes to $BACKUP_DIR (default /backups):
#   daily/mahal-<stamp>.db.age     pg_dump custom format, encrypted to BACKUP_AGE_RECIPIENT
#   daily/mahal-<stamp>.files.age  tar of FILE_STORAGE_ROOT, encrypted the same way
#   weekly/, monthly/              copies kept on Sundays and on the 1st of the month
#   status/last.json               result of the last run; status/last-ok.json of the last good one
# Retention: 7 daily, 4 weekly, 12 monthly (override with KEEP_DAILY, KEEP_WEEKLY, KEEP_MONTHLY).
# Only the PUBLIC age key is on the server. The private key stays off the server; it is only
# needed to restore (see restore.sh).
set -eu

KIND="${1:-nightly}"
REQUEST_ID="${2:-}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
FILES_DIR="${FILE_STORAGE_ROOT:-/var/lib/mahal/files}"
KEEP_DAILY="${KEEP_DAILY:-7}"
KEEP_WEEKLY="${KEEP_WEEKLY:-4}"
KEEP_MONTHLY="${KEEP_MONTHLY:-12}"
: "${BACKUP_AGE_RECIPIENT:?set BACKUP_AGE_RECIPIENT (age public key, age1...)}"
: "${PGHOST:?}" "${PGDATABASE:?}" "${PGUSER:?}"

STAMP="$(date +%Y%m%d-%H%M%S)"
STARTED="$(date -Iseconds)"
mkdir -p "$BACKUP_DIR/daily" "$BACKUP_DIR/weekly" "$BACKUP_DIR/monthly" "$BACKUP_DIR/status"
TMP="$BACKUP_DIR/.tmp-$STAMP"
mkdir -p "$TMP"

write_status() {
  # $1 status, $2 message. Plain printf JSON: values are generated here, never user input.
  printf '{"status":"%s","kind":"%s","request_id":"%s","started_at":"%s","finished_at":"%s","database":"%s","files":"%s","database_bytes":%s,"files_bytes":%s,"database_sha256":"%s","message":"%s"}\n' \
    "$1" "$KIND" "$REQUEST_ID" "$STARTED" "$(date -Iseconds)" "${DB_NAME:-}" "${FILES_NAME:-}" \
    "${DB_BYTES:-0}" "${FILES_BYTES:-0}" "${DB_SHA:-}" "$2" > "$BACKUP_DIR/status/last.json.tmp"
  mv "$BACKUP_DIR/status/last.json.tmp" "$BACKUP_DIR/status/last.json"
}

DONE=0
fail() {
  DONE=1
  rm -rf "$TMP"
  write_status failed "$1"
  echo "backup failed: $1" >&2
  exit 1
}
# Any other failure (set -e, a signal) still leaves a "failed" status for the app to show.
trap '[ "$DONE" = 1 ] || fail "unexpected error"' EXIT
trap 'exit 1' HUP INT TERM

DB_NAME="mahal-$STAMP.db.age"
FILES_NAME="mahal-$STAMP.files.age"

# 1. Database: custom format so pg_restore can restore selectively; encrypted as it streams.
# POSIX sh has no pipefail, so pg_dump's exit code is passed out through a file.
{ pg_dump --format=custom --no-owner --no-privileges; echo $? > "$TMP/rc"; } \
  | age -r "$BACKUP_AGE_RECIPIENT" -o "$TMP/$DB_NAME" || fail "encryption failed"
[ "$(cat "$TMP/rc")" = "0" ] || fail "pg_dump failed"
rm -f "$TMP/rc"

# 2. Uploaded files.
if [ -d "$FILES_DIR" ]; then
  { tar -C "$FILES_DIR" -cf - .; echo $? > "$TMP/rc"; } \
    | age -r "$BACKUP_AGE_RECIPIENT" -o "$TMP/$FILES_NAME" || fail "encryption failed"
  [ "$(cat "$TMP/rc")" = "0" ] || fail "file archive failed"
  rm -f "$TMP/rc"
else
  FILES_NAME=""
fi

DB_BYTES="$(wc -c < "$TMP/$DB_NAME" | tr -d ' ')"
DB_SHA="$(sha256sum "$TMP/$DB_NAME" | cut -d' ' -f1)"
FILES_BYTES=0
[ -n "$FILES_NAME" ] && FILES_BYTES="$(wc -c < "$TMP/$FILES_NAME" | tr -d ' ')"
mv "$TMP"/* "$BACKUP_DIR/daily/"
rm -rf "$TMP"

# 3. Weekly and monthly copies (hard links: no extra space).
copy_to() {
  for f in "$DB_NAME" $FILES_NAME; do
    ln -f "$BACKUP_DIR/daily/$f" "$BACKUP_DIR/$1/$f" 2>/dev/null || cp "$BACKUP_DIR/daily/$f" "$BACKUP_DIR/$1/$f"
  done
}
[ "$(date +%u)" = "7" ] && copy_to weekly
[ "$(date +%d)" = "01" ] && copy_to monthly

# 4. Retention: keep the newest N database backups per tier, with their file archives.
prune() {
  dir="$BACKUP_DIR/$1"
  keep="$2"
  for f in "$dir"/*.db.age; do
    [ -e "$f" ] && basename "$f"
  done | sort -r | tail -n +"$((keep + 1))" | while read -r old; do
    rm -f "$dir/$old" "$dir/${old%.db.age}.files.age"
  done
}
prune daily "$KEEP_DAILY"
prune weekly "$KEEP_WEEKLY"
prune monthly "$KEEP_MONTHLY"

write_status ok "Backup completed"
DONE=1
cp "$BACKUP_DIR/status/last.json" "$BACKUP_DIR/status/last-ok.json"
echo "backup ok: $DB_NAME ($DB_BYTES bytes)"
