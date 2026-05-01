# Deployment

Этот файл — playbook для развёртывания и эксплуатации PadelBook.
Архитектура и принципы кода живут в [ARCHITECTURE.md](./ARCHITECTURE.md).

## Топология прод-окружения

```
Telegram WebApp
       │
       ▼
   Vercel (frontend, HTTPS)
       │   /api/*   /papi/*   /health
       ▼  (rewrites через vercel.json)
   195.133.81.14:8000 ◀── backend (uvicorn под systemd)
       │
       ├── Postgres (host, 5432)
       └── Redis (host, 6379)

   bot (aiogram, polling, тоже systemd)
```

Сервис `padel-payments` отключён в мае 2026 — payments переехал в `app.domains.payments` внутри backend.

## Регулярный деплой (мерж в main)

CI workflow [`.github/workflows/deploy-vps-services.yml`](./.github/workflows/deploy-vps-services.yml)
делает:
1. scp всех `apps/backend/`, `apps/bot/`, `shared/` на VPS в `/opt/padel/`
2. Перегенерирует `.env` файлы из GitHub secrets
3. `pip install -e .` в обоих venv'ах (подхватывает новые зависимости)
4. `alembic upgrade head` на backend (миграции)
5. Останавливает старый `padel-payments` если он есть, удаляет файл сервиса
6. systemd: `restart padel-backend padel-bot`
7. Smoke test: `curl /health`, `is-active` обоих сервисов
8. Обновляет Telegram menu button URL

Тригерится push'ем в `main` (по путям `apps/backend/**`, `apps/bot/**`, `shared/**`).

Frontend деплоится отдельно через [`deploy-frontend-vercel.yml`](./.github/workflows/deploy-frontend-vercel.yml) на любой push в main.

## GitHub secrets, которые workflow читает

| Secret | Используется для |
|---|---|
| `VPS_HOST` | scp/ssh target |
| `VPS_USER` | обычно `root` |
| `VPS_SSH_KEY` | приватный ключ (тот, чей public в `~/.ssh/authorized_keys` на VPS) |
| `BACKEND_DATABASE_URL` | `postgresql+asyncpg://...` |
| `BACKEND_REDIS_URL` | `redis://localhost:6379/0` |
| `BACKEND_SECRET_KEY` | случайный 64-байт hex |
| `BACKEND_CORS_ORIGINS` | список через запятую, включая Vercel-домен |
| `BACKEND_ADMIN_TELEGRAM_IDS` | через запятую |
| `BOT_TOKEN` | от @BotFather |
| `BOT_SECRET` | произвольный shared secret для бот↔backend |
| `BOT_WEBAPP_URL` | URL Vercel-приложения |
| `BOT_BACKEND_URL` | `http://195.133.81.14:8000` (бот идёт сюда напрямую с того же хоста) |
| `BOT_REDIS_URL` | `redis://localhost:6379/0` |
| **`ZIINA_API_KEY`** | новый — был в `apps/payments/.env`, теперь нужен в backend |
| **`ZIINA_WEBHOOK_SECRET`** | то же |
| **`ZIINA_TEST_MODE`** | `false` для прода, `true` для тестов |
| `SENTRY_DSN` | опц. — пусто = выключен |

После слияния payments в backend три ZIINA-секрета должны быть в env у backend
сервиса. Если этого нет — Ziina-вебхук не пройдёт HMAC-проверку и платежи
перестанут обрабатываться.

## Бэкапы

Cron-задача на VPS делает ежедневный `pg_dump`:
- Файл: `/opt/backups/padelbook_dump.sh`
- Расписание: `/etc/cron.d/padelbook-backup` — `0 3 * * *`
- Хранение: 14 дней
- Локация: `/opt/backups/padelbook/padelbook_YYYYMMDD_HHMMSS.dump.gz`
- Ручной запуск: `bash /opt/backups/padelbook_dump.sh`
- Восстановление: `gunzip -c <file>.dump.gz | sudo -u postgres pg_restore -d padelbook --clean --if-exists`

В архитектурном бэклоге — добавить sync на S3/B2 (сейчас бэкапы только
локальные — потеря VPS = потеря бэкапов). Снапшоты Hetzner покрывают
этот сценарий, но это другой уровень granularity.

## Ручной деплой (если CI недоступен)

```bash
# С локальной машины
ssh root@195.133.81.14 "systemctl stop padel-backend"

# Залить код
rsync -avz --delete --exclude='.venv' --exclude='__pycache__' \
  apps/backend/ root@195.133.81.14:/opt/padel/apps/backend/
rsync -avz --delete --exclude='.venv' --exclude='__pycache__' \
  apps/bot/ root@195.133.81.14:/opt/padel/apps/bot/

# На VPS
ssh root@195.133.81.14 << 'EOF'
cd /opt/padel/apps/backend
.venv/bin/pip install -e .
.venv/bin/alembic upgrade head

cd /opt/padel/apps/bot
.venv/bin/pip install -e .

systemctl restart padel-backend padel-bot
sleep 3
curl -fsS http://127.0.0.1:8000/health
systemctl is-active padel-backend padel-bot
EOF
```

## Откат

```bash
ssh root@195.133.81.14 << 'EOF'
systemctl stop padel-backend padel-bot

# Восстановить последний бэкап БД
LATEST=$(ls -t /opt/backups/padelbook/padelbook_*.dump.gz | head -1)
gunzip -c "$LATEST" | sudo -u postgres pg_restore -d padelbook --clean --if-exists

# Восстановить старый код (если делался code_*.tar.gz)
LATEST_CODE=$(ls -t /opt/backups/padelbook/code_*.tar.gz 2>/dev/null | head -1)
if [ -n "$LATEST_CODE" ]; then
  rm -rf /opt/padel/apps
  tar -xzf "$LATEST_CODE" -C /opt
fi

systemctl start padel-backend padel-bot
EOF
```

## Что ещё нужно для прод-полноты

| Что | Где сделать | Заметки |
|---|---|---|
| HTTPS на API | через `gip_nginx` (уже на VPS, обслуживает 80/443 для других проектов) с certbot для нового домена | Нужен домен, направленный на 195.133.81.14. Сейчас Vercel rewrites решают mixed-content — браузер видит только HTTPS-Vercel, а Vercel внутри ходит в HTTP. Это работает, но добавление прямого HTTPS даёт прозрачность для Ziina webhook напрямую. |
| Backups → off-VPS | rclone в Backblaze B2/S3, добавить в cron | Защита от потери всего VPS |
| Sentry | `SENTRY_DSN` в GitHub Secrets | Код уже подключён, no-op без DSN |
| Мониторинг uptime | hetzner status / uptimerobot на `/health` | 60-секундный интервал |
| Алерт на failed-outbox | scheduled SQL: `SELECT count(*) FROM outbox WHERE status='dead'` → telegram | Защита от потерянных уведомлений |

## Эндпоинты для проверки

- `GET /health` — backend жив
- `GET /api/v1/internal/wallet-reconcile/summary` (с `X-Bot-Secret`) — целостность кошельков
- `journalctl -u padel-backend -n 50 --no-pager` на VPS — последние логи
- `systemctl status padel-backend` — состояние сервиса
