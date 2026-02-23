# PadelBook — Project Context for Claude

## Что это
Telegram Mini App для бронирования падел-кортов. Монорепо с тремя сервисами.

## Структура
```
apps/
  frontend/   — React 18 + TypeScript + Vite + Tailwind (SPA, Telegram Mini App)
  backend/    — FastAPI + SQLAlchemy async + asyncpg + PostgreSQL
  bot/        — aiogram 3 (Telegram бот, skeleton — хендлеры ещё не написаны)
shared/types/ — общие TypeScript типы
```

## Стек
- **Frontend**: React 18, Vite, TanStack Query, Zustand, axios, Tailwind CSS
  - API: `VITE_API_URL ?? 'http://localhost:8000'` в `src/lib/api.ts`
- **Backend**: FastAPI, SQLAlchemy 2.0 async, asyncpg, Alembic, Redis, Pydantic
  - Роуты: `/api/v1/users`, `/api/v1/courts`, `/api/v1/bookings`, `/api/v1/tournaments`
  - Auth: заголовок `X-Init-Data: dev:<tg_id>` (dev) или Telegram initData (prod)
- **Bot**: aiogram 3, подключается к backend через `BACKEND_URL`
- **DB**: PostgreSQL 16, Redis 7

## Dev-окружение
```bash
docker compose up   # поднимает postgres + redis + backend + bot + frontend
```
Фронт: http://localhost:5173 (Vite dev, прокси /api → :8000)
Бэк: http://localhost:8000

## Тесты (backend)
```bash
cd apps/backend && pytest tests/ -v
```
- Фикстуры в `tests/conftest.py` — function-scoped engine (drop_all/create_all на каждый тест)
- `TEST_DATABASE_URL` env var обязателен

## CI/CD
`.github/workflows/ci.yml`:
- **push to main/develop + PRs**: lint + тесты
- **push to main только**: build Docker → push GHCR → SSH deploy на VPS

GHCR образы:
- `ghcr.io/a1231231123bc/padelbooking/backend:latest`
- `ghcr.io/a1231231123bc/padelbooking/bot:latest`

## Продакшн

### Деплой
- **Frontend**: Vercel (автодеплой из `apps/frontend/`, уже подключён)
- **Backend + Bot + DB**: Docker Compose на VPS

### VPS
- **IP**: 195.133.81.14 (Hetzner, Amsterdam)
- **Docker**: установлен
- **Рабочая директория**: `/opt/padelbook/`

### Файлы продакшна
- `docker-compose.prod.yml` — production stack с GHCR образами
- `nginx/nginx.conf` — reverse proxy (HTTP, HTTPS закомментирован)

### GitHub Secrets (нужно добавить)
| Secret | Статус |
|--------|--------|
| `VPS_HOST` | ❌ не добавлен |
| `VPS_USER` | ❌ не добавлен (`root`) |
| `VPS_SSH_KEY` | ❌ не добавлен |
| `GHCR_TOKEN` | ❌ не добавлен |

### `.env` на VPS (`/opt/padelbook/.env`)
Нужно создать с:
```
POSTGRES_PASSWORD=...
DATABASE_URL=postgresql+asyncpg://postgres:...@postgres:5432/padelbook
REDIS_URL=redis://redis:6379/0
SECRET_KEY=...
BOT_TOKEN=...  # известен
```

### На чём остановились
SSH с локального Mac на VPS не работал (не нашли нужный ключ).
Варианты решения:
1. Открыть Claude в терминале и выполнить setup оттуда
2. Написать web-интерфейс для SSH-подключения через Claude

## Vercel
- `apps/frontend/vercel.json` — настроен (SPA rewrites + security headers)
- Нужно добавить env var `VITE_API_URL=http://195.133.81.14` в Vercel Settings
  (после SSL — заменить на `https://api.yourdomain.com`)
