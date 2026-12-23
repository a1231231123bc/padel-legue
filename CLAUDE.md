# PadelBook — Project Context for Claude

## Жёсткие правила Bloom (Павел, 23.12.2026)
1. У платной игры игроку всегда доступны оба способа оплаты: наличными на месте и по ссылке. Не убирать ни один.
2. Приложение Bloom на 23.12.2026 (коммит `65a6282`) это эталон. Существующие экраны и поведение не менять без прямой просьбы Павла.

Что входит в эталон и какие проверки его охраняют: `docs/bloom-etalon.md`.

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

## Схема БД (PostgreSQL)

Модели: `apps/backend/app/models/`. Всего 8 таблиц.

### users — Пользователи
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK, autoincrement |
| telegram_id | BigInteger | unique, not null, index |
| username | String(64) | nullable |
| first_name | String(128) | not null |
| last_name | String(128) | nullable |
| photo_url | String(512) | nullable |
| level | String(4) | not null, default "C" — enum: D-, D, D+, C-, C, C+ |
| role | String(20) | not null, default "user" — enum: user, organizer, admin, superadmin |
| organizer_approved | Boolean | not null, default false |
| is_active | Boolean | not null, default true |
| games_count | Integer | not null, default 0 |
| wins_count | Integer | not null, default 0 |
| rating | Float | not null, default 5.0 |
| created_at | DateTime(tz) | not null, server_default now() |
| updated_at | DateTime(tz) | not null, server_default now(), onupdate now() |

Связи: → bookings (1:N organizer), → booking_players (1:N), → tournaments (1:N organizer), → tournament_participants (1:N)

### courts — Корты
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK, autoincrement |
| name | String(128) | not null |
| description | Text | nullable |
| maps_url | String(512) | nullable |
| court_type | String(32) | not null, default "indoor" |
| surface | String(64) | not null, default "artificial_grass" |
| price_per_hour | Float | not null |
| currency | String(8) | not null, default "AED" |
| capacity | Integer | not null, default 4 |
| rating | Float | not null, default 5.0 |
| reviews_count | Integer | not null, default 0 |
| amenities | ARRAY(String) | not null, default [] |
| image_url | String(512) | nullable |
| is_active | Boolean | not null, default true |
| open_time | String(5) | not null, default "08:00" |
| close_time | String(5) | not null, default "22:00" |
| slot_duration | Integer | not null, default 60 (мин) |
| created_at | DateTime(tz) | not null, server_default now() |

Связи: → bookings (1:N), → tournament_matches (1:N)

### bookings — Бронирования
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK, autoincrement |
| code | String(16) | unique, not null, index — человекочитаемый код (PDB-XXXX) |
| court_id | Integer | FK → courts.id (RESTRICT), not null, index |
| organizer_id | Integer | FK → users.id (RESTRICT), not null, index |
| date | Date | not null |
| start_time | Time | not null |
| end_time | Time | not null |
| duration_hours | Integer | not null, default 1 |
| status | Enum(BookingStatus) | not null, default "pending" — pending/confirmed/cancelled/completed |
| total_price | Float | not null |
| currency | String(8) | not null, default "AED" |
| payment_method | String(32) | nullable |
| payment_id | String(128) | nullable |
| reminder_sent | Boolean | not null, default false |
| created_at | DateTime(tz) | not null, server_default now() |
| updated_at | DateTime(tz) | not null, server_default now(), onupdate now() |

Unique constraint: `uq_court_slot` (court_id, date, start_time) — защита от двойного бронирования.
Связи: → court (N:1), → organizer/User (N:1), → booking_players (1:N, cascade delete-orphan)

### booking_players — Участники бронирований (M:N users↔bookings)
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK, autoincrement |
| booking_id | Integer | FK → bookings.id (CASCADE), not null, index |
| user_id | Integer | FK → users.id (CASCADE), not null, index |
| is_confirmed | Boolean | not null, default false |
| joined_at | DateTime(tz) | not null, server_default now() |

Unique constraint: `uq_booking_player` (booking_id, user_id)

### tournaments — Турниры
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK |
| title | String(200) | not null |
| description | Text | nullable |
| organizer_id | Integer | FK → users.id, not null |
| format | Enum(TournamentFormat) | not null — round_robin/single_elimination/americano/mexicano/king_of_court/doubles_matches |
| status | Enum(TournamentStatus) | not null, default "draft" — draft/registration/active/completed/cancelled |
| date | String(10) | not null |
| start_time | String(8) | not null |
| venue_name | String(200) | not null, default "" |
| courts_count | Integer | not null, default 1 |
| min_level | String(4) | not null, default "D-" |
| max_level | String(4) | not null, default "C+" |
| format_settings | JSON | not null, default {} |
| max_participants | Integer | not null |
| entry_code | String(8) | unique, not null — автогенерируемый код входа |
| created_at | DateTime(tz) | not null, server_default now() |

Связи: → organizer/User (N:1), → tournament_participants (1:N, cascade), → tournament_matches (1:N, cascade)

### tournament_participants — Участники турниров
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK |
| tournament_id | Integer | FK → tournaments.id, not null |
| user_id | Integer | FK → users.id, not null |
| partner_id | Integer | FK → users.id, nullable — партнёр для парного формата |
| seed | Integer | nullable |

Unique constraint: `uq_tournament_participant` (tournament_id, user_id)

### tournament_matches — Матчи турниров
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK |
| tournament_id | Integer | FK → tournaments.id, not null |
| court_id | Integer | FK → courts.id, nullable |
| round | Integer | not null — номер раунда |
| match_number | Integer | not null — номер матча в раунде |
| scheduled_time | String(8) | nullable |
| team1_player1_id | Integer | FK → users.id, nullable |
| team1_player2_id | Integer | FK → users.id, nullable |
| team2_player1_id | Integer | FK → users.id, nullable |
| team2_player2_id | Integer | FK → users.id, nullable |
| status | Enum(MatchStatus) | not null, default "scheduled" — scheduled/pending_confirmation/completed |
| score_team1 | String(50) | nullable |
| score_team2 | String(50) | nullable |
| winner_team | Integer | nullable — 1 или 2 |
| submitted_by_id | Integer | FK → users.id, nullable |

Связи: → tournament (N:1), → court (N:1), → 4 FK на users (игроки), → submitted_by/User (N:1)

### notifications — Уведомления
| Колонка | Тип | Ограничения |
|---|---|---|
| id | Integer | PK, autoincrement |
| user_id | Integer | FK → users.id, not null, index |
| type | String(64) | not null |
| title | String(200) | not null |
| body | Text | nullable |
| link_url | String(500) | nullable |
| is_read | Boolean | not null, default false |
| created_at | DateTime(tz) | not null, server_default now() |

### Граф связей (справка)
```
users ─┬─< bookings              (organizer_id)
       ├─< booking_players       (user_id)
       ├─< tournaments            (organizer_id)
       ├─< tournament_participants (user_id, partner_id)
       ├─< tournament_matches     (team1/2_player1/2_id, submitted_by_id)
       └─< notifications          (user_id)

courts ─┬─< bookings              (court_id)
        └─< tournament_matches    (court_id)

bookings ──< booking_players      (booking_id)
tournaments ─┬─< tournament_participants (tournament_id)
             └─< tournament_matches      (tournament_id)
```

## Vercel
- `apps/frontend/vercel.json` — настроен (SPA rewrites + security headers)
- Нужно добавить env var `VITE_API_URL=http://195.133.81.14` в Vercel Settings
  (после SSL — заменить на `https://api.yourdomain.com`)
