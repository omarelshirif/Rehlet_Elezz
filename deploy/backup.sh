#!/usr/bin/env bash
# Daily backup of the database and uploaded images. Keeps 14 days.
# Cron: 30 2 * * * /opt/rehlet/app/deploy/backup.sh >> /var/log/rehlet-backup.log 2>&1
# Copy /opt/rehlet/backups to another machine too: a backup on the same disk won't
# survive losing that disk.
set -euo pipefail

BACKUP_DIR=/opt/rehlet/backups
APP_DIR=/opt/rehlet/app
STAMP=$(date +%F)

set -a
# shellcheck disable=SC1091
source "$APP_DIR/.env"
set +a

mkdir -p "$BACKUP_DIR/media"

PGPASSWORD="$POSTGRES_PASSWORD" pg_dump \
    --host="${POSTGRES_HOST:-127.0.0.1}" --username="$POSTGRES_USER" --format=custom \
    --file="$BACKUP_DIR/db-$STAMP.dump" "$POSTGRES_DB"

# Images only ever get added, so a running copy is enough.
rsync -a "$APP_DIR/media/" "$BACKUP_DIR/media/"

find "$BACKUP_DIR" -maxdepth 1 -name 'db-*.dump' -mtime +14 -delete
echo "$(date '+%F %T') backup finished"
