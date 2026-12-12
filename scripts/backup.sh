#!/usr/bin/env bash
# Back up the database and uploaded files of a docker-compose deployment.
#
#   scripts/backup.sh                 # writes to ./backups
#   BACKUP_DIR=/mnt/backups KEEP_DAYS=30 scripts/backup.sh
#
# Schedule daily (crontab -e):   15 2 * * *  cd /path/to/Nkabom-Fix && scripts/backup.sh >> backups/backup.log 2>&1
# Copy the backup folder off the server too (another machine or object storage): a backup on the same disk
# does not survive losing that disk.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
COMPOSE="${COMPOSE:-docker compose}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

db_file="$BACKUP_DIR/db-$stamp.dump"
up_file="$BACKUP_DIR/uploads-$stamp.tar.gz"

$COMPOSE exec -T db pg_dump -U nkabom -d nkabom --format=custom > "$db_file.part"
mv "$db_file.part" "$db_file"
$COMPOSE exec -T backend tar -C /data -czf - uploads > "$up_file.part"
mv "$up_file.part" "$up_file"

# Sanity check: the dump must be readable.
$COMPOSE exec -T db pg_restore --list < "$db_file" > /dev/null

find "$BACKUP_DIR" -name 'db-*.dump' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name 'uploads-*.tar.gz' -mtime +"$KEEP_DAYS" -delete
echo "Backup written: $db_file ($(du -h "$db_file" | cut -f1)), $up_file ($(du -h "$up_file" | cut -f1))"
