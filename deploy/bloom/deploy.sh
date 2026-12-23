#!/usr/bin/env bash
# Deploy / update Bloom Padel from a local checkout (run on the Mac):
#   deploy/bloom/deploy.sh [ssh-target]     default: root@161.35.16.55
#
# 1. Builds the frontend (locally if pnpm exists, else in a throwaway
#    node container on the server) with this instance's bot username.
#    Stops first if a paid game no longer offers both cash and the payment link.
# 2. Uploads backend + bot sources and the built frontend.
# 3. Rebuilds and restarts the bloom-padel compose stack (migrations run
#    automatically through the `migrate` service).
# Does not touch .env, Caddy or anything outside /opt/bloom-padel.
set -euo pipefail
TARGET=${1:-root@161.35.16.55}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
REMOTE=/opt/bloom-padel

BOT=$(ssh "$TARGET" "sed -n 's/^TELEGRAM_BOT_USERNAME=\\([A-Za-z0-9_]*\\).*/\\1/p' $REMOTE/.env" | tr -d '@ ')
[ -n "$BOT" ] || { echo "TELEGRAM_BOT_USERNAME is empty in $REMOTE/.env"; exit 1; }
echo "→ bot: @$BOT"
# Card payments only when a Ziina account is fully configured (key, webhook secret,
# test mode off), the same rule as card_payments_ready in the backend; otherwise cash on site.
if ssh "$TARGET" "{ { grep -Eq '^ZIINA_API_KEY=[^[:space:]#]+' $REMOTE/.env \
      && grep -Eq '^ZIINA_WEBHOOK_SECRET=[^[:space:]#]+' $REMOTE/.env; } \
    || { grep -Eq '^ZIINA_2_API_KEY=[^[:space:]#]+' $REMOTE/.env \
      && grep -Eq '^ZIINA_2_WEBHOOK_SECRET=[^[:space:]#]+' $REMOTE/.env; }; } \
  && grep -Eiq '^ZIINA_TEST_MODE=(false|0|no|off)([[:space:]]|\$)' $REMOTE/.env"; then CARD=on; else CARD=off; fi
echo "→ card payments: $CARD"

# Bloom look (VITE_THEME=bloom), same-origin API (Caddy proxies /api), SPA at "/", this instance's bot.
FRONT_ENV=(VITE_THEME=bloom VITE_API_URL= VITE_APP_BASE_PATH=/ VITE_TELEGRAM_BOT_USERNAME=$BOT VITE_TG_BOT_USERNAME=$BOT VITE_CARD_PAYMENTS=$CARD)

if command -v pnpm >/dev/null; then
  echo "→ building frontend locally"
  ( cd "$ROOT/apps/frontend" && pnpm install --frozen-lockfile && env "${FRONT_ENV[@]}" pnpm test && env "${FRONT_ENV[@]}" pnpm build )
  rsync -az --delete "$ROOT/apps/frontend/dist/" "$TARGET:$REMOTE/frontend.new/"
else
  # Peak ~650 MB for ~10 s (measured), capped at 900 MB.
  echo "→ no local pnpm: building frontend on the server in a throwaway node container"
  ssh "$TARGET" "mkdir -p $REMOTE/build/frontend"
  rsync -az --delete --exclude node_modules --exclude dist \
    "$ROOT/apps/frontend/" "$TARGET:$REMOTE/build/frontend/"
  ENV_FLAGS=$(printf -- '-e %s ' "${FRONT_ENV[@]}")
  ssh "$TARGET" "docker run --rm -m 900m -e NODE_OPTIONS=--max-old-space-size=700 $ENV_FLAGS \
      -v $REMOTE/build/frontend:/w -w /w node:20-alpine \
      sh -c 'corepack enable && corepack prepare pnpm@9 --activate && pnpm install --frozen-lockfile && pnpm test && pnpm build' \
    && rm -rf $REMOTE/frontend.new && mv $REMOTE/build/frontend/dist $REMOTE/frontend.new \
    && rm -rf $REMOTE/build/frontend/node_modules"
fi
# The static landing page has the bot link baked in.
ssh "$TARGET" "sed -i 's/PadelBooking66_bot/$BOT/g' $REMOTE/frontend.new/landing/index.html 2>/dev/null || true"

echo "→ uploading"
ssh "$TARGET" "mkdir -p $REMOTE/src/apps"
rsync -az --delete --exclude '__pycache__' --exclude '.venv' --exclude '.env' \
  "$ROOT/apps/backend" "$ROOT/apps/bot" "$TARGET:$REMOTE/src/apps/"
rsync -az "$ROOT/deploy/bloom/docker-compose.yml" "$ROOT/deploy/bloom/backup.sh" "$TARGET:$REMOTE/"

echo "→ restarting stack"
ssh "$TARGET" bash -s <<REMOTE_SCRIPT
set -euo pipefail
cd $REMOTE
chmod +x backup.sh
test -f .env || { echo "missing $REMOTE/.env"; exit 1; }
docker compose build
# Pavel's rule: the bot offers both the payment link and cash. Nothing goes live otherwise.
docker compose run --rm --no-deps -T backend python -m scripts.check_payment_rule </dev/null
docker compose up -d
rm -rf frontend.old; [ -d frontend ] && mv frontend frontend.old; mv frontend.new frontend
sleep 5
docker compose ps
curl -fsS http://127.0.0.1:8100/health && echo
REMOTE_SCRIPT
