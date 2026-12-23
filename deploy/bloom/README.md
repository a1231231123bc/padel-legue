# Bloom Padel instance

A separate PadelBook instance for the Bloom Padel community, on the same code
line as PadelBook prod (v1.34 + rating, branch claude/project-thread-mrzjcr): own database,
own Telegram bot, own address. Same code as PadelBook.

**Server:** DigitalOcean droplet `aifc-prod` (161.35.16.55), shared with
Forge, Delovo and Supabase. Everything lives in `/opt/bloom-padel`.
**Address:** https://bloom.161-35-16-55.sslip.io (TLS by the host Caddy).

| Piece | Where |
|---|---|
| Postgres 16, Redis 7 | compose, not published, 256 MB / 64 MB limits |
| Backend (FastAPI) | compose, `127.0.0.1:8100`, 320 MB limit |
| Bot (aiogram) | compose, 256 MB limit (uses ~150 MB) |
| Frontend | static files in `/opt/bloom-padel/frontend`, served by Caddy |
| Backups | `backup.sh`, daily cron: the last 14 dumps in `/opt/bloom-padel/backups`, one per day for 30 days in `backups/daily` |

## First install (once)
1. `mkdir -p /opt/bloom-padel` and create `/opt/bloom-padel/.env` from
   `env.example` (`chmod 600`).
2. From a local checkout: `deploy/bloom/deploy.sh`.
3. Append `Caddyfile.snippet` to `/etc/caddy/Caddyfile`, then
   `caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy`.
4. Cron: `15 3 * * * /opt/bloom-padel/backup.sh >> /var/log/bloom-backup.log 2>&1`.
5. In @BotFather set the bot's Menu Button / Web App URL to the address above.

## Update
`deploy/bloom/deploy.sh` again. Migrations run automatically.

## AI assistants (MCP)
Admins connect Claude or ChatGPT to `https://<address>/mcp`; the steps and the
list of connections are on the site under `/accounting/assistant`. It needs
`WEBAPP_URL` in `.env` and the `@assistant` block from `Caddyfile.snippet` in
`/etc/caddy/Caddyfile` (`deploy.sh` does not touch Caddy: add it by hand once).
To let another assistant in, add its site to `MCP_REDIRECT_HOSTS`.
To switch everything off, set `MCP_ENABLED` to `false` in `docker-compose.yml`.
Check: `curl -i https://<address>/mcp` answers 401 with `WWW-Authenticate`.

## Restore a dump
`docker compose exec -T postgres pg_restore -U bloom -d bloom --clean < backups/<file>.dump`

## Community group

`COMMUNITY_CHAT_SHARED` in `docker-compose.yml` makes one Telegram group serve the
whole club: an admin adds the bot to the group (or sends `/link` there), and
everybody's games are announced in it. The group linked last wins.
Every admin also gets the DMs about sign-ups and drop-outs, not only the organizer
(an admin with god mode off gets them only for their own games).

## Journal

Every change of data is written to the `journal` table by database triggers, together with
refused requests and the talk with the bot. Admins read and download it on the site under
`/accounting/journal`. It is append-only: no row can be changed or deleted. A new table needs
a trigger or an entry in `NOT_TRACKED` (`app/domains/journal/models.py`); a test checks that.
