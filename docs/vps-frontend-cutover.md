# VPS frontend cut-over

Moving the SPA from Vercel to the shared `gip-pro.com` nginx on the VPS.
After this is done, Telegram Mini App will open `https://gip-pro.com/app`
and the Vercel deployment becomes redundant.

## Architecture

```
Telegram WebApp
       │
       ▼
gip-pro.com (gip_nginx, 443/TLS)
       ├── /app/        → padelbook-frontend container  (static SPA)
       ├── /api/        → 172.22.0.1:8000               (padel-backend systemd)
       └── /            → 301 → /app/
```

`padelbook-frontend` container is built and run by
`.github/workflows/deploy-frontend-vps.yml` on every push to `main` that
touches `apps/frontend/**`. The workflow ships pre-built `dist/`, builds
a thin nginx:alpine image, and attaches it to the `infra_default`
network so `gip_nginx` can resolve `padelbook-frontend` by name.

The first switch-over below is a one-time manual change on the VPS.

## One-time switch (run on VPS as root)

1. **Wait for at least one successful `deploy-frontend-vps.yml` run on
   main** — that ensures `/opt/padel-frontend/` exists and the
   `padelbook-frontend` container is up.

2. **Edit `/opt/gip/infra/nginx/gip_routes.inc`** — replace its body
   with the version below. Keeps `/api/` pointing at the padel backend
   (already on the host at port 8000) and switches `/` and `/app/` to
   the padelbook SPA. `gip_frontend` / `gip_api` / `gip_ai` upstreams
   stay defined but are no longer routed to.

   ```nginx
   client_max_body_size 200m;
   add_header X-Content-Type-Options nosniff always;
   add_header X-Frame-Options SAMEORIGIN always;
   add_header Referrer-Policy strict-origin-when-cross-origin always;

   add_header Access-Control-Allow-Origin $http_origin always;
   add_header Access-Control-Allow-Credentials "true" always;
   add_header Access-Control-Allow-Methods "GET, POST, PATCH, PUT, DELETE, OPTIONS" always;
   add_header Access-Control-Allow-Headers "Authorization, Content-Type, Accept, X-Init-Data, X-Admin-Secret" always;

   # Padelbook backend lives on the host (systemd, :8000), reachable from
   # docker via the infra_default gateway.
   location /api/ {
       if ($request_method = OPTIONS) { return 204; }
       proxy_pass http://172.22.0.1:8000;
       proxy_set_header Host $host;
       proxy_set_header X-Real-IP $remote_addr;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
       proxy_read_timeout 60s;
   }
   location = /health { proxy_pass http://172.22.0.1:8000/health; }

   # Padelbook SPA — built with base=/app/.
   location /app/ {
       proxy_pass http://padelbook-frontend/;
       proxy_set_header Host $host;
       proxy_set_header X-Real-IP $remote_addr;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
   }

   # Root → SPA
   location = / {
       return 301 /app/;
   }
   ```

3. **Reload nginx**:

   ```bash
   docker exec gip_nginx nginx -t && docker exec gip_nginx nginx -s reload
   ```

4. **Update Telegram Mini App URL** (GitHub Secret + redeploy bot):

   ```bash
   gh secret set BOT_WEBAPP_URL -R a1231231123bc/padelBooking \
     --body 'https://gip-pro.com/app'
   gh workflow run deploy-vps-services.yml -R a1231231123bc/padelBooking
   ```

   The VPS deploy workflow calls Telegram `setChatMenuButton` with the
   new URL, so the bot menu refreshes automatically.

5. **Verify**:
   - `curl -fsSL https://gip-pro.com/ -o /dev/null -w '%{http_code} → %{redirect_url}\n'` → `301 → https://gip-pro.com/app/`
   - `curl -fsSL https://gip-pro.com/app/ | grep '<title>'` → SPA HTML
   - `curl -fsS https://gip-pro.com/api/v1/courts/` → backend JSON
   - Open the bot in Telegram, tap the Play Padel button, check the WebApp loads.

6. **Stop the old gip containers (safe rollback path: just `docker start`):**

   ```bash
   docker stop gip_frontend gip_api gip_ai
   ```

   They stay defined for fast rollback. Delete them later when this is
   battle-tested:

   ```bash
   docker rm gip_frontend gip_api gip_ai
   ```

7. **Disable the Vercel workflow** — rename
   `.github/workflows/deploy-frontend-vercel.yml` to
   `deploy-frontend-vercel.yml.disabled` (or delete) in a follow-up PR.

## Rollback

If the new SPA is broken at `gip-pro.com/app`:

```bash
# 1. Restart Vercel deploy
gh secret set BOT_WEBAPP_URL -R a1231231123bc/padelBooking \
  --body 'https://frontend-weld-phi-25.vercel.app'
gh workflow run deploy-vps-services.yml -R a1231231123bc/padelBooking

# 2. Restore the original /opt/gip/infra/nginx/gip_routes.inc
#    (backup it BEFORE step 2 above) and reload nginx.

# 3. Bring gip containers back up
docker start gip_frontend gip_api gip_ai
```
