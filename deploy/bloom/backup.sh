#!/usr/bin/env bash
# Daily Postgres dump for Bloom Padel. Keeps the last 14 dumps.
# Cron (root):  15 3 * * * /opt/bloom-padel/backup.sh >> /var/log/bloom-backup.log 2>&1
set -euo pipefail
DIR=/opt/bloom-padel/backups
mkdir -p "$DIR"
cd /opt/bloom-padel
STAMP=$(date +%Y%m%d-%H%M%S)
docker compose exec -T postgres pg_dump -U bloom -d bloom --format=custom > "$DIR/bloom-$STAMP.dump"
ls -1t "$DIR"/bloom-*.dump | tail -n +15 | xargs -r rm --
echo "$(date -Is) ok bloom-$STAMP.dump"
