#!/usr/bin/env bash
# Postgres dump for Bloom Padel, run daily by cron and by hand before a deploy.
# Keeps the last 14 dumps, and apart from them the first dump of each of the
# last 30 days: a day with many deploys must not push the older days out.
# Cron (root):  15 3 * * * /opt/bloom-padel/backup.sh >> /var/log/bloom-backup.log 2>&1
set -euo pipefail
ROOT=${BLOOM_ROOT:-/opt/bloom-padel}
DIR=$ROOT/backups
DAILY=$DIR/daily
mkdir -p "$DAILY"
cd "$ROOT"
STAMP=$(date +%Y%m%d-%H%M%S)
NEW=$DIR/bloom-$STAMP.dump
trap 'rm -f "$NEW.part"' EXIT
docker compose exec -T postgres pg_dump -U bloom -d bloom --format=custom > "$NEW.part"
# A cut-off dump has no readable table of contents: never let it replace a good one.
docker compose exec -T postgres pg_restore --list < "$NEW.part" > /dev/null
mv "$NEW.part" "$NEW"
TODAY=$DAILY/bloom-${STAMP%-*}.dump
[ -e "$TODAY" ] || ln "$NEW" "$TODAY"
ls -1t "$DIR"/bloom-*.dump | tail -n +15 | xargs -r rm --
ls -1 "$DAILY"/bloom-*.dump | sort -r | tail -n +31 | xargs -r rm --
echo "$(date -Is) ok bloom-$STAMP.dump"
