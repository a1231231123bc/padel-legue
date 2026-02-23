# 🎾 PadelBook — Telegram Mini App

Приложение для бронирования кортов для падела.

## Структура монорепо

```
padel/
├── apps/
│   ├── frontend/     # React + TypeScript + Vite + Tailwind CSS
│   ├── backend/      # Python FastAPI + SQLAlchemy 2.0 async
│   └── bot/          # aiogram 3 Telegram Bot
├── shared/
│   └── types/        # Общие TypeScript типы
├── docker-compose.yml
└── .github/workflows/
```

## Быстрый старт

### 1. Запуск инфраструктуры
```bash
docker-compose up -d
```

### 2. Backend
```bash
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # заполнить переменные
alembic upgrade head
uvicorn app.main:app --reload
```

### 3. Bot
```bash
cd apps/bot
python -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env  # заполнить BOT_TOKEN
python main.py
```

### 4. Frontend
```bash
cd apps/frontend
npm install
npm run dev
```

## Переменные окружения

| Переменная | Описание |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Redis connection string |
| `BOT_TOKEN` | Telegram Bot API token |
| `SECRET_KEY` | JWT secret key |
| `WEBAPP_URL` | Frontend URL (для бота) |

## CI/CD (GitHub Actions)

В репозитории настроены workflow:
- `CI` — проверки frontend/backend/bot на `push` и `pull_request`
- `Deploy Frontend (Vercel)` — автодеплой `apps/frontend` в Vercel при `push` в `main`
- `Deploy Backend & Bot (VPS)` — автодеплой `apps/backend` и `apps/bot` на VPS при `push` в `main`

### Обязательные GitHub Secrets

Для Vercel:
- `VERCEL_TOKEN`
- `VERCEL_ORG_ID`
- `VERCEL_PROJECT_ID`

Для VPS деплоя:
- `VPS_HOST`
- `VPS_USER`
- `VPS_SSH_KEY`
- `BACKEND_DATABASE_URL`
- `BACKEND_REDIS_URL`
- `BACKEND_SECRET_KEY`
- `BACKEND_CORS_ORIGINS`
- `BOT_TOKEN`
- `BOT_BACKEND_URL`
- `BOT_REDIS_URL`
- `BOT_WEBAPP_URL`
