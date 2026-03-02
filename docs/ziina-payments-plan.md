# Интеграция платежей через Ziina API

## Обзор Ziina

- Платёжный провайдер для ОАЭ (AED + другие валюты)
- API: `https://api-v2.ziina.com/api`
- Авторизация: `Authorization: Bearer <access_token>`
- Модель: **Payment Intent** — создаём intent → пользователь переходит на hosted-страницу оплаты → возврат на success/cancel URL
- Webhook: POST на наш endpoint при смене статуса (`payment_intent.status.updated`)
- Тестовый режим: параметр `test: true` при создании intent + тестовые карты (4242 4242 4242 4242)

## Текущее состояние проекта

Модель `bookings` уже имеет поля для оплаты:
- `total_price` (Float) — рассчитывается как `court.price_per_hour × duration_hours`
- `currency` (String, default "AED")
- `payment_method` (String, nullable) — пока заполняется вручную
- `payment_id` (String, nullable) — пока не используется
- `status` — pending → confirmed → completed / cancelled

**Что нужно:** связать эти поля с реальным платёжным flow через Ziina.

## Платёжный flow

```
Пользователь                    Frontend                 Backend                    Ziina
    |                              |                        |                         |
    |-- нажимает "Оплатить" ------>|                        |                         |
    |                              |-- POST /bookings/{id}/pay -->|                   |
    |                              |                        |-- POST /payment_intent ->|
    |                              |                        |<-- { id, redirect_url } -|
    |                              |                        |                         |
    |                              |<-- { redirect_url } ---|                         |
    |<-- редирект на Ziina --------|                        |                         |
    |                              |                        |                         |
    |-- оплачивает на Ziina page ---------------------------------------->|          |
    |                              |                        |                         |
    |                              |                        |<-- webhook: completed ---|
    |                              |                        |-- booking.status = confirmed
    |                              |                        |-- уведомление игрокам   |
    |                              |                        |                         |
    |<-- редирект на success_url --|                        |                         |
    |                              |-- GET /bookings/{id} ->|                         |
    |                              |<-- { status: confirmed }|                        |
```

## Ziina API — ключевые эндпоинты

### POST /payment_intent — создать платёж
```json
{
  "amount": 15000,           // 150 AED в филсах (× 100)
  "currency_code": "AED",
  "message": "Бронирование корта PDB-4821",
  "success_url": "https://app.padelbook.ae/bookings/{PAYMENT_INTENT_ID}/success",
  "cancel_url": "https://app.padelbook.ae/bookings/{PAYMENT_INTENT_ID}/cancel",
  "failure_url": "https://app.padelbook.ae/bookings/{PAYMENT_INTENT_ID}/failure",
  "test": false
}
```
Ответ содержит `id`, `redirect_url`, `status`.

### GET /payment_intent/{id} — проверить статус
Статусы: `requires_payment_instrument` → `requires_user_action` → `pending` → `completed` / `failed` / `canceled`

### POST /webhook — настроить вебхук
```json
{
  "url": "https://api.padelbook.ae/api/v1/payments/webhook",
  "secret": "our_webhook_secret"
}
```
Событие: `payment_intent.status.updated` — приходит POST с `{ event, data }`.
HMAC-подпись в заголовке `X-Hmac-Signature` (SHA-256 от body).

### POST /refund — возврат средств
Принимает `payment_intent_id` и `amount`.

## План реализации

### Этап 1 — Backend: сервис платежей

**1.1. Конфигурация**
- Новые env vars: `ZIINA_API_KEY`, `ZIINA_WEBHOOK_SECRET`, `ZIINA_TEST_MODE` (true/false)
- Добавить в `app/config.py`

**1.2. Ziina-клиент** (`app/services/ziina.py`)
- `create_payment_intent(amount_aed, currency, message, booking_code)` → `{ id, redirect_url }`
- `get_payment_intent(intent_id)` → `{ status, amount, ... }`
- `create_refund(intent_id, amount)` → `{ id, status }`
- Обработка ошибок, retry, логирование

**1.3. Миграция БД**
- Новая колонка `bookings.ziina_intent_id` (String, nullable, index) — ID платёжного intent
- Новая колонка `bookings.paid_at` (DateTime, nullable) — когда оплачено
- (Опционально) Отдельная таблица `payments` если нужна история попыток:
  | Колонка | Тип | Описание |
  |---|---|---|
  | id | Integer | PK |
  | booking_id | FK → bookings | Бронирование |
  | ziina_intent_id | String | ID intent в Ziina |
  | amount | Integer | Сумма в филсах |
  | currency | String | Валюта |
  | status | String | requires_payment_instrument / pending / completed / failed / canceled |
  | created_at | DateTime | Когда создан |
  | updated_at | DateTime | Последнее обновление |

**1.4. Роутер платежей** (`app/routers/payments.py`)
- `POST /api/v1/bookings/{id}/pay` — создаёт payment intent, сохраняет `ziina_intent_id`, возвращает `redirect_url`
- `POST /api/v1/payments/webhook` — принимает webhook от Ziina, верифицирует HMAC, обновляет статус booking
- `GET /api/v1/bookings/{id}/payment-status` — polling-эндпоинт (fallback если webhook задержался)
- `POST /api/v1/bookings/{id}/refund` — возврат (admin only)

**1.5. Бизнес-логика при получении webhook**
- `completed` → booking.status = confirmed, booking.paid_at = now(), booking.payment_method = "ziina", booking.payment_id = intent_id → отправить уведомление всем игрокам
- `failed` → booking.status остаётся pending, уведомить организатора
- `canceled` → booking.status = cancelled

### Этап 2 — Frontend: UI оплаты

**2.1. Кнопка "Оплатить"**
- На странице бронирования (статус pending) — кнопка "Оплатить — X AED"
- По нажатию: `POST /bookings/{id}/pay` → получить `redirect_url` → `window.location.href = redirect_url`
- В Telegram Mini App: использовать `Telegram.WebApp.openLink(redirect_url)` или inline redirect

**2.2. Страницы возврата**
- `/bookings/:intentId/success` — "Оплата прошла успешно", polling статуса, показ подтверждения
- `/bookings/:intentId/cancel` — "Оплата отменена", кнопка "Попробовать снова"
- `/bookings/:intentId/failure` — "Ошибка оплаты", кнопка повтора

**2.3. Индикация статуса**
- В списке бронирований и на карточке: бейдж "Ожидает оплаты" / "Оплачено" / "Возврат"
- Таймер: если не оплачено за N минут — автоотмена (cron/background task)

### Этап 3 — Webhook и безопасность

- Верификация HMAC-подписи (`X-Hmac-Signature`) — обязательно
- Whitelist IP Ziina: `3.29.184.186`, `3.29.190.95`, `20.233.47.127`
- Идемпотентность: повторный webhook с тем же intent_id не должен менять уже обработанный статус
- Логирование всех webhook-вызовов

### Этап 4 — Тестирование

- `ZIINA_TEST_MODE=true` → все intent создаются с `test: true`
- Тестовые карты: `4242 4242 4242 4242` (Visa), `5555 5555 5555 4444` (MC)
- Любая дата в будущем, любой CVV
- E2E тест: создать бронирование → оплатить тестовой картой → проверить webhook → статус confirmed

### Этап 5 — Расширение (позже)

- Разделение оплаты между игроками (split payment)
- Оплата участия в турнирах (аналогичный flow, но для tournaments)
- История платежей в профиле пользователя
- Автовозврат при отмене бронирования

## Env vars (нужно добавить)

| Переменная | Где | Описание |
|---|---|---|
| `ZIINA_API_KEY` | Backend .env | Bearer-токен для Ziina API |
| `ZIINA_WEBHOOK_SECRET` | Backend .env | Секрет для HMAC-верификации webhook |
| `ZIINA_TEST_MODE` | Backend .env | `true` для dev/staging, `false` для prod |

## Что нужно получить от Ziina

1. Зарегистрировать аккаунт на https://ziina.com/business/connect
2. Получить access token
3. Настроить webhook URL после деплоя backend
