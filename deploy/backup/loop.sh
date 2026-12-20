#!/bin/sh
# Backup scheduler for the backup container: the nightly run at BACKUP_TIME (India time,
# default 01:30) and on-demand runs requested from the app (a file in $BACKUP_REQUEST_DIR).
set -eu
BACKUP_DIR="${BACKUP_DIR:-/backups}"
BACKUP_TIME="${BACKUP_TIME:-01:30}"
REQUEST_DIR="${BACKUP_REQUEST_DIR:-$BACKUP_DIR/requests}"
mkdir -p "$REQUEST_DIR" "$BACKUP_DIR"
# The app (another user, another container) drops request files here.
chmod 0777 "$REQUEST_DIR"
# Encrypted backups are private to this container; status files and listings stay readable.
umask 022
last_nightly=""
echo "backup scheduler started; nightly at $BACKUP_TIME"
while true; do
  today="$(date +%F)"
  if [ "$(date +%H:%M)" = "$BACKUP_TIME" ] && [ "$last_nightly" != "$today" ]; then
    last_nightly="$today"
    /usr/local/bin/backup.sh nightly || true
  fi
  for req in "$REQUEST_DIR"/*.req; do
    [ -e "$req" ] || continue
    id="$(basename "$req" .req)"
    rm -f "$req"
    # The request id comes from a file name the app wrote; allow only safe characters.
    case "$id" in *[!A-Za-z0-9-]*) continue ;; esac
    /usr/local/bin/backup.sh manual "$id" || true
  done
  sleep 20
done
