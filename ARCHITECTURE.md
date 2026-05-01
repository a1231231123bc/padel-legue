# PadelBook — Architecture

Карта того, как сервисы устроены **сейчас** (после рефакторинга 2026-05) и
куда мы движемся. Этот документ — короткая справка для решений в духе
"куда положить новый код"; он не повторяет CLAUDE.md (бизнес-контекст и
схема БД), а говорит о структуре.

## Топология

```
                    ┌──────────────────────┐
                    │  Telegram Mini App   │  Vercel
                    │  React + Vite SPA    │  • lazy-loaded admin/payments
                    └──────────┬───────────┘  • ErrorBoundary + ProtectedRoute
                               │ X-Init-Data
                               ▼
            ┌──────────────────────────────────┐
            │  Nginx :80 (HTTPS — TODO)        │
            └────────┬─────────────┬───────────┘
                     │             │
              ┌──────▼─────┐  ┌────▼──────┐
              │  backend   │◄─┤ payments  │  HTTP + X-Bot-Secret
              │  FastAPI   │─►│  FastAPI  │  ↔ Ziina webhook
              │  :8000     │  │  :8001    │
              │            │  │           │
              │  scheduler │  │           │
              │  • outbox  │  │           │
              │  • cron    │  │           │
              └─────┬──────┘  └─────┬─────┘
                    │     общая    │
                    └────► Postgres ◄┘
                          + Redis

              ┌──────────────┐
              │  bot aiogram │ ───► backend /api/v1/internal/*
              └──────────────┘
```

## Backend — структура модулей

```
apps/backend/app/
  main.py              FastAPI app + lifespan(scheduler)
  config.py            pydantic-settings
  database.py          async engine, Base, get_db()
  dependencies.py      auth (Telegram initData), role guards
  scheduler.py         in-process background tasks (asyncio)

  models/              SQLAlchemy ORM models (Tournament, User, Outbox, …)
  schemas/             Pydantic IO schemas
  repositories/        Data access — one class per aggregate root
  services/            Cross-cutting effects (telegram, outbox, court)
  routers/             FastAPI routers — wire HTTP to repositories/services

  domains/             ◀── new since 2026-05
    tournaments/
      formats/         Strategy pattern: one file per tournament format
        base.py        Protocol contract
        round_robin.py
        americano.py
        mexicano.py
        king_of_court.py
        doubles_matches.py
        single_elimination.py
        social_games.py
        __init__.py    Registry: get_format(TournamentFormat) → strategy
```

**Правило:** в `domains/<x>/` живёт логика, специфичная для одного домена.
Когда модуль становится крупнее ~300 строк, переезжаем в `domains/`.
Сейчас пилотный домен — `tournaments/formats`. Следующие кандидаты:
`payments` (после слияния с backend), `notifications` (когда выйдем за
пределы Telegram).

## Outbox — как использовать

Любой код, которому нужно надёжно отправить Telegram-сообщение, **не вызывает
Telegram напрямую**, а кладёт строку в `outbox`:

```python
from app.services.outbox import enqueue

async def some_handler(db: AsyncSession, user_id: int, text: str) -> None:
    # … бизнес-логика, INSERT/UPDATE …
    await enqueue(
        db,
        kind="telegram.sendMessage",
        payload={"chat_id": user_id, "text": text},
    )
    # commit вместе с бизнес-операцией → side-effect не потеряется
```

Доступные `kind`:
- `telegram.sendMessage` — payload: `chat_id`, `text`, опционально `button_*`, `message_thread_id`, `parse_mode`
- `telegram.editMessage` — payload: `chat_id`, `message_id`, `text`, опционально `reply_markup`, `parse_mode`

Воркер ([app/scheduler.py](apps/backend/app/scheduler.py)) тикает каждые 5 секунд,
берёт до 50 строк через `FOR UPDATE SKIP LOCKED`, диспатчит, retries по
exponential backoff (30s → 2m → 10m → 1h → 6h, 5 попыток → `dead`).

Старый `send_telegram_message` всё ещё используется существующим кодом.
**Новый код пишем через outbox.** Постепенно переведём существующие
call-sites — это безопасно делать по одному.

## Frontend — структура

```
apps/frontend/src/
  App.tsx              Routes + ErrorBoundary + Suspense (lazy chunks)
  main.tsx             Bootstrap, QueryClient, telegram init
  components/
    ErrorBoundary.tsx
    ProtectedRoute.tsx ← gates /admin/*
    layout/, ui/, …
  pages/               одна страница = один файл
  lib/
    api.ts             ⚠ 1100+ строк, кандидат на разделение по доменам
    telegram.ts        Telegram WebApp helpers
  stores/              Zustand (только booking draft)
```

### Code-splitting

Страницы делятся на:
- **Hot path** (eager-loaded в основной bundle): home, courts, booking, profile, tournaments list/detail, onboarding
- **Lazy** (отдельные chunks): admin/*, payments/*, create/edit tournament, submit score, notifications, app info

Это сделано через `React.lazy(() => import(...))`. Suspense с спиннером
оборачивает все Routes.

## Что осталось в архитектурном бэклоге

| Приоритет | Что | Почему ждёт |
|---|---|---|
| 🔴 | **Свернуть `payments` в `backend.domains.payments`** | Самая большая победа: убирает sync chain между сервисами и общую БД с двумя владельцами. Требует миграционного плана и окна деплоя. |
| 🔴 | **Append-only ledger для wallet** | Заменяет mutable `balance` на `SUM(transactions)`. Убирает race conditions физически. Требует сначала reconciliation скрипта (сверить что balance == sum). |
| 🟡 | **Перевести существующие Telegram-вызовы на outbox** | Сейчас новый код пишем через outbox, старый код напрямую. Постепенная миграция call-site за call-site. |
| 🟡 | **Разбить `TournamentDetailPage.tsx` (1318 LOC) на табы-роуты** | `/tournaments/:id/(overview|players|matches|leaderboard)`. Каждый таб — отдельный модуль с lazy-загрузкой данных. |
| 🟡 | **Разделить `lib/api.ts` по доменам** | Сейчас один большой клиент. `api/tournaments.ts`, `api/payments.ts`, … |
| 🟡 | **HTTPS в nginx** | Let's Encrypt + certbot. |
| 🟢 | **Sentry** | Errors visibility. |
| 🟢 | **Structured logs** (JSON) | Loki/journalctl-friendly. |
| 🟢 | **pg_dump cron → S3/B2** | Бэкапы вместо snapshot-only. |
| 🟢 | **Тесты на critical path** | Сейчас 0. Минимум: wallet credit/debit под параллелью, tournament join race. |

## Принципы, по которым добавляем код

1. **Деньги атомарны**. Любой код, меняющий wallet или payment, — внутри одной транзакции с pessimistic lock. Никогда не доверяем in-memory подсчётам, всегда `SELECT ... FOR UPDATE` + `COUNT(*)`.
2. **Side-effects через outbox**. Код, который что-то меняет в Postgres И шлёт в Telegram/Ziina/email, делает второе через outbox в той же транзакции.
3. **ProtectedRoute — UX**. Авторизация всё равно проверяется на сервере. Frontend-гард только чтобы не было flash страницы.
4. **Strategy для разных вариантов одного действия**. Если в коде появился `if format == 'X': … elif format == 'Y': …` — это запрос на новый файл в `domains/<x>/<thing>/`.
5. **Lazy-load всё, что не нужно при первом открытии**. Бандл TG Mini App грузится по 3G в Дубае.

## Где это решали

- ноябрь 2025 — первая версия, всё в `backend`
- февраль 2026 — выделение `payments` отдельным сервисом (для Ziina webhook'а)
- май 2026 — добавили `domains/tournaments/formats/` (strategy), outbox + scheduler, ErrorBoundary, ProtectedRoute, lazy chunks. Зафиксировали этот документ.
