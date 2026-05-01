# PadelBook — Architecture

Карта того, как сервисы устроены **сейчас** (после слияния `payments` в
backend и перехода на append-only ledger, май 2026) и куда мы движемся.
Этот документ — короткая справка для решений в духе "куда положить новый
код"; он не повторяет CLAUDE.md (бизнес-контекст и схема БД), а говорит о
структуре.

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
            └────────────────┬─────────────────┘
                             │
                  ┌──────────▼──────────┐
                  │  backend (FastAPI)  │  • domains: tournaments, payments, ...
                  │  :8000              │  • outbox + cron via APScheduler
                  │                     │  ◀── Ziina webhook
                  └─────────┬───────────┘
                            │
                       Postgres
                       Redis

              ┌──────────────┐
              │  bot aiogram │ ───► backend /api/v1/internal/*
              └──────────────┘
```

**Изменения в мае 2026:**
- ✅ Сервис `payments` свёрнут в `backend/app/domains/payments/`
- ✅ Wallet → append-only ledger; колонка `balance` удалена, всё считается из транзакций
- ✅ Внутренние HTTP-вызовы между сервисами заменены на прямые вызовы функций в одной DB-транзакции

## Backend — структура модулей

```
apps/backend/app/
  main.py              FastAPI app + lifespan(scheduler)
  config.py            pydantic-settings
  database.py          async engine, Base, get_db()
  dependencies.py      auth (Telegram initData), role guards
  scheduler.py         in-process background tasks (asyncio)
  logging_setup.py     structlog (JSON in prod, pretty in dev)
  middleware.py        request_id + http.request access log

  models/              SQLAlchemy ORM (User, Court, Booking, Tournament,
                       Notification, Outbox + ре-экспорт payments-моделей)
  schemas/             Pydantic IO schemas
  repositories/        Data access — one class per aggregate root
  services/            Cross-cutting (telegram, outbox, court)
  routers/             FastAPI routers — wire HTTP to repositories/services

  domains/
    tournaments/
      formats/         Strategy pattern: one file per tournament format
        round_robin.py americano.py mexicano.py king_of_court.py
        doubles_matches.py single_elimination.py social_games.py
        __init__.py    Registry: get_format(TournamentFormat) → strategy

    payments/                   ◀── merged in 2026-05 (was apps/payments/)
      models/
        payment.py     Payment, PaymentStatus
        wallet.py      UserWallet (identity row), WalletTransaction (ledger),
                       TransactionType
      schemas/         Pydantic IO
      services/
        ziina.py       async HTTP client for Ziina API
        wallet.py      credit/debit/get_balance — append-only, FOR UPDATE
        wallet_reconcile.py   ledger consistency audit
        post_payment.py       edit-pay-DM after Ziina webhook
      routers/
        payments.py    /api/v1/payments/*
        wallet.py      /api/v1/wallet/*
```

**Правило:** в `domains/<x>/` живёт логика, специфичная для одного домена.
Кросс-доменные вызовы — только через явный сервисный слой (например
tournaments→payments через `services.wallet.credit_wallet`).

## Wallet — append-only ledger

Балансы пользователей хранятся **только** как сумма транзакций.

```python
# Чтение баланса:
from app.domains.payments.services.wallet import get_balance
balance = await get_balance(db, user_id)  # SUM(amount)

# Запись (только через эти helpers):
from app.domains.payments.services.wallet import credit_wallet, debit_wallet

await credit_wallet(db, user_id, amount=500, tx_type=TransactionType.manual_credit)
await debit_wallet(db, user_id, amount=200, tx_type=TransactionType.booking_debit)
```

**Concurrency:** `credit_wallet` / `debit_wallet` сначала берут
`SELECT ... FOR UPDATE` на строке `user_wallets` для этого пользователя,
потом считают `SUM` и вставляют новую `WalletTransaction`. Это серийная
точка — параллельные debit'ы одного юзера никогда не уйдут в минус.

`balance_after` на `WalletTransaction` — снимок баланса в момент
транзакции (для UI / истории). Реконсиляция (`wallet_reconcile.py`)
проверяет что последний `balance_after` для каждого юзера сходится с
`SUM(amount)`. Любое расхождение значит — кто-то писал в `WalletTransaction`
в обход `credit_wallet`/`debit_wallet`. Не делайте так.

## Outbox — как использовать

Любой код, которому нужно надёжно отправить Telegram-сообщение, **не
вызывает Telegram напрямую**, а кладёт строку в `outbox`:

```python
from app.services.notifications import enqueue_telegram_message

await enqueue_telegram_message(
    db,
    chat_id=user.telegram_id,
    text="Турнир начался!",
    button_text="Открыть",
    button_url="https://t.me/...",
)
# commit вместе с бизнес-операцией → side-effect не потеряется
```

`kind` доступны:
- `telegram.sendMessage` — payload: `chat_id`, `text`, опц. `button_*`, `message_thread_id`, `parse_mode`
- `telegram.editMessage` — payload: `chat_id`, `message_id`, `text`, опц. `reply_markup`, `parse_mode`

Воркер в [app/scheduler.py](apps/backend/app/scheduler.py) тикает каждые 5 секунд,
берёт до 50 строк через `FOR UPDATE SKIP LOCKED`, диспатчит, retries по
exponential backoff (30s → 2m → 10m → 1h → 6h, 5 попыток → `dead`).

Старый `send_telegram_message` всё ещё используется существующим кодом
(где нужен немедленный `message_id`). Новый код пишем через outbox.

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
    apiClient.ts       axios instance + getInitData
    api/               api по доменам:
      courts.ts users.ts bookings.ts tournaments.ts
      notifications.ts admin.ts payments.ts
    api.ts             barrel re-export для обратной совместимости
    telegram.ts        Telegram WebApp helpers
  stores/              Zustand (только booking draft)
```

**Code-splitting:** hot path (home/courts/booking/profile/tournaments
list+detail/onboarding) — eager. Всё остальное (admin/*, payments result
pages, create-tournament, submit-score, notifications, app-info,
confirm-invite) — `React.lazy()` отдельными chunks.

После слияния payments-сервиса с backend, `paymentsApi` теперь алиас
`api`. Все запросы идут на тот же backend host через
`/api/v1/payments/*`.

## Что осталось в архитектурном бэклоге

| Приоритет | Что | Почему |
|---|---|---|
| 🟡 | **Перевести существующие `send_telegram_message` call-sites на outbox** | Постепенная миграция call-site за call-site — они потеряют возможность немедленно вернуть `message_id`, но получат retry-on-failure. |
| 🟡 | **Разбить `TournamentDetailPage.tsx` (1318 LOC) на табы-роуты** | `/tournaments/:id/(overview|players|matches|leaderboard)`, каждый — отдельный модуль с lazy-загрузкой данных. |
| 🟡 | **HTTPS в nginx** | Let's Encrypt + certbot. |
| 🟢 | **Sentry** | Errors visibility. |
| 🟢 | **pg_dump cron → S3/B2** | Бэкапы вместо snapshot-only. |

## Принципы для нового кода

1. **Деньги атомарны и append-only**. Никаких прямых `INSERT INTO wallet_transactions` —
   только через `credit_wallet`/`debit_wallet`. Никаких UPDATE на старых
   транзакциях. Pessimistic lock на `user_wallets` сериализует параллельных
   писателей.
2. **Side-effects через outbox**. Код, который меняет состояние в Postgres И
   шлёт что-то наружу (Telegram, email, webhooks), делает второе через outbox
   в той же транзакции.
3. **ProtectedRoute — UX**. Авторизация всё равно проверяется на сервере.
   Frontend-гард только чтобы не было flash страницы.
4. **Strategy для разных вариантов одного действия**. Если в коде появился
   `if format == 'X': … elif format == 'Y': …` — это запрос на новый файл
   в `domains/<x>/<thing>/`.
5. **Lazy-load всё, что не нужно при первом открытии**. Бандл TG Mini App
   грузится по 3G в Дубае.
6. **Один процесс — одна БД-транзакция**. Не вызывай свой же backend по
   HTTP. Делай прямой вызов сервисного слоя в той же session.

## Где это решали

- ноябрь 2025 — первая версия, всё в `backend`
- февраль 2026 — выделение `payments` отдельным сервисом (для Ziina webhook'а)
- май 2026 (повтор) — добавили `domains/tournaments/formats/` (strategy),
  outbox + scheduler, ErrorBoundary, ProtectedRoute, lazy chunks, structlog,
  тесты на critical path
- **май 2026 (текущая)** — `payments` свёрнут обратно в backend как
  `domains/payments/`, wallet переведён на append-only ledger, удалён
  отдельный alembic chain, удалены cross-service HTTP вызовы.
