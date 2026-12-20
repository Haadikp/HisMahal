# Backup worker: pg_dump matching the database version, age for encryption, rclone for the
# optional off-site copy (OFFSITE_REMOTE).
FROM postgres:18-alpine
RUN apk add --no-cache age rclone tzdata
ENV TZ=Asia/Kolkata
COPY backup.sh restore.sh loop.sh drill.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/backup.sh /usr/local/bin/restore.sh /usr/local/bin/loop.sh /usr/local/bin/drill.sh
# Runs as root so it can own the backup volume and open the request folder to the app's user.
# It has no published ports and talks only to the database.
CMD ["/usr/local/bin/loop.sh"]
