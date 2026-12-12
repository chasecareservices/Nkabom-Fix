#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh. REPLACES the current database and uploads.
#
#   scripts/restore.sh backups/db-20261212T021500Z.dump backups/uploads-20261212T021500Z.tar.gz
#
# Test this regularly on a separate machine: a backup is only proven once it has been restored.
set -euo pipefail
cd "$(dirname "$0")/.."

db_file="${1:?Usage: restore.sh <db-*.dump> [uploads-*.tar.gz]}"
up_file="${2:-}"
COMPOSE="${COMPOSE:-docker compose}"

if [ "${FORCE:-}" != "1" ]; then
  read -r -p "This replaces ALL current data with $db_file. Type RESTORE to continue: " answer
  [ "$answer" = "RESTORE" ] || { echo "Cancelled."; exit 1; }
fi

$COMPOSE stop backend
$COMPOSE exec -T db pg_restore -U nkabom -d nkabom --clean --if-exists --no-owner < "$db_file"
if [ -n "$up_file" ]; then
  $COMPOSE run --rm -T --no-deps --entrypoint sh backend -c 'rm -rf /data/uploads/* && tar -C /data -xzf -' < "$up_file"
fi
$COMPOSE start backend
echo "Restore complete."
