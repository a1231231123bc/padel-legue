# Уведомления турниров в Telegram-боте

Документ описывает, как работают уведомления о турнирах: когда и кому отправляются, каналы доставки, deep links.

## Архитектура

```
Backend (FastAPI)                    Пользователь
─────────────────                    ────────────
Tournament API action
       │
       ▼
_notify(user_ids, chat_ids, ...)
       │
       ├──► NotificationRepository.create_many()  → запись в БД (лента в приложении)
       │
       └──► broadcast_telegram_message()          → Telegram Bot API (ЛС пользователю)
```

Каждое уведомление:
1. **Сохраняется в БД** (таблица `notifications`) — отображается в разделе «Уведомления» в Mini App.
2. **Отправляется в Telegram** (если у пользователя `telegram_id > 0`) — сообщение в личку бота с кнопкой.

**Файлы:**
- [`apps/backend/app/routers/tournaments.py`](../apps/backend/app/routers/tournaments.py) — вызовы `_notify()` при событиях турнира.
- [`apps/backend/app/services/telegram_notifications.py`](../apps/backend/app/services/telegram_notifications.py) — формирование deep links и отправка в Telegram.
- [`apps/backend/app/repositories/notification.py`](../apps/backend/app/repositories/notification.py) — сохранение уведомлений в БД.

---

## Уведомления для организатора

Организатор получает уведомления о событиях своих турниров.

| Событие | type | Триггер | Заголовок | Получатель |
|---------|------|---------|-----------|------------|
| Турнир создан | `tournament_created` | POST /tournaments | 🏆 Турнир создан: {title} | Организатор |
| Открыта регистрация | `tournament_registration_open` | POST open-registration | 🟢 Открыта регистрация: {title} | Все участники (в т.ч. организатор) |
| Новый участник | `tournament_participant_joined` | POST join | ✅ Новый участник: {first_name} | Организатор |
| Состав изменён (kick) | `tournament_participant_kicked` | POST kick | 🛡️ Состав турнира изменен | Все участники |
| Состав изменён (replace) | `tournament_participant_replaced` | POST replace | 🛡️ Состав турнира изменен | Все участники |
| Состав изменён (manual) | `tournament_participant_added_manual` | POST manual | 🛡️ Состав турнира изменен | Все участники |
| Турнир начался | `tournament_started` | POST start | 🚀 Турнир начался: {title} | Все участники |
| Турнир завершён | `tournament_completed` | POST close-registration / complete / submit последнего матча | ✅ Набор завершён / 🏁 Турнир завершен | Все участники |
| Турнир отменён | `tournament_cancelled` | POST cancel | ⛔ Турнир отменен: {title} | Все участники |
| Результат матча внесён | `match_completed` | POST score | ✅ Организатор внес результат матча | Все участники |

**Важно:** `tournament_participant_joined` — единственное уведомление, которое получает **только организатор** (не все участники). Остальные события рассылаются всем участникам, включая организатора.

---

## Уведомления для участника

Участник получает уведомления о событиях, связанных с его участием в турнире.

### Участник — вступил / вышел / приглашение

| Событие | type | Триггер | Заголовок | Получатель |
|---------|------|---------|-----------|------------|
| Записан в турнир | `tournament_joined` | POST join / confirm-invite / manual | ✅ Вы зарегистрированы / Вы добавлены в турнир | Участник |
| В листе ожидания | `tournament_waitlisted` | POST join (турнир полон) | ⏳ Вы в листе ожидания: {title} | Участник |
| Приглашение из листа | `tournament_waitlist_invited` | leave / kick / decline (место освободилось) | 🎉 Место освободилось: {title} | Следующий в листе |
| Вышел из турнира | `tournament_left` | POST leave / decline | ↩️ Вы вышли / Вы отклонили приглашение | Участник |
| Исключён из турнира | `tournament_participant_kicked` | POST kick | ⛔ Вы исключены из турнира: {title} | Исключённый |
| Заменён в турнире | `tournament_participant_replaced` | POST replace | ♻️ Вас заменили / ✅ Вы добавлены в турнир | Старый и новый участник |

### Участник — общие события турнира

Те же события, что и организатор: `tournament_registration_open`, `tournament_started`, `tournament_completed`, `tournament_cancelled`, `match_completed`, `tournament_participant_*` (для «остальных»).

---

## Типы и содержимое (справочник)

| type | Заголовок | body | Кнопка | Ссылка |
|------|-----------|------|--------|--------|
| `tournament_created` | 🏆 Турнир создан: {title} | 📅 {date} {time}, 🔑 Код: {code} | Открыть турнир | tournament_{code} |
| `tournament_registration_open` | 🟢 Открыта регистрация: {title} | 📅 {date} {time}, 🔑 Код | Открыть турнир | tournament_{code} |
| `tournament_participant_joined` | ✅ Новый участник: {name} | Турнир: {title}, 👥 N/M | Открыть турнир | tournament_{code} |
| `tournament_joined` | ✅ Вы зарегистрированы / Вы добавлены | 📅 {date} {time}, 🔑 Код | Открыть турнир | tournament_{code} |
| `tournament_waitlisted` | ⏳ Вы в листе ожидания | 📅 {date} {time}, «Мы уведомим...» | Открыть турнир | tournament_{code} |
| `tournament_waitlist_invited` | 🎉 Место освободилось | Подтвердите участие в приложении! | **Подтвердить** | **tournament_confirminvite_{code}** |
| `tournament_left` | ↩️ Вы вышли / Вы отклонили приглашение | — | Открыть турнир | tournament_{code} |
| `tournament_started` | 🚀 Турнир начался | 🎾 Проверьте матчи и вносите результаты | Открыть турнир | tournament_{code} |
| `tournament_completed` | ✅ Набор завершён / 🏁 Турнир завершен | Все участники собраны / Проверьте итоговую таблицу | Открыть турнир | tournament_{code} |
| `tournament_cancelled` | ⛔ Турнир отменен | Если оплачивали — средства на баланс | Открыть турнир | tournament_{code} |
| `tournament_participant_kicked` | ⛔ Вы исключены / 🛡️ Состав изменен | — / Участник удален: {name} | Открыть турнир | tournament_{code} |
| `tournament_participant_replaced` | ♻️ Вас заменили / ✅ Вы добавлены / 🛡️ Состав изменен | Новый участник / Код / {old} → {new} | Открыть турнир | tournament_{code} |
| `tournament_participant_added_manual` | 🛡️ Состав турнира изменен | Добавлен участник: {name} | Открыть турнир | tournament_{code} |
| `match_completed` | ✅ Организатор внес результат матча | — | Открыть турнир | tournament_{code} |

---

## Deep links

Формат ссылок на турнир:

- **Страница турнира:** `https://t.me/{bot}/{app}?startapp=tournament_{ENTRY_CODE}`
- **Подтверждение приглашения из листа:** `https://t.me/{bot}/{app}?startapp=tournament_confirminvite_{ENTRY_CODE}`

При клике на deep link открывается Mini App:
- `tournament_{code}` → `/tournaments/{id}`
- `tournament_confirminvite_{code}` → `/tournaments/{id}/confirm-invite`

Функции в коде: `tournament_deep_link()`, `tournament_confirm_invite_deep_link()` в [`telegram_notifications.py`](../apps/backend/app/services/telegram_notifications.py).

---

## Фильтрация Telegram

Сообщения в Telegram отправляются только пользователям с `telegram_id > 0` (реальные аккаунты Telegram). Ручные учётки с `telegram_id = 0` не получают push в Telegram, но уведомления сохраняются в БД и видны в ленте в приложении.

В `broadcast_telegram_message` отфильтровываются пустые `chat_id`: `unique_ids = {chat_id for chat_id in chat_ids if chat_id}`.

---

## Потоки по ролям

### Организатор создаёт турнир

1. `tournament_created` → организатор

### Организатор открывает регистрацию

1. `tournament_registration_open` → все текущие участники (часто только организатор)

### Участник присоединяется

1. `tournament_participant_joined` → организатор
2. `tournament_joined` → участник

### Участник в листе ожидания

1. `tournament_waitlisted` → участник

### Место освободилось (leave/kick/decline)

1. `tournament_left` → вышедший (если leave)
2. `tournament_waitlist_invited` → следующий в листе (кнопка «Подтвердить», ссылка на confirm-invite)

### Участника исключили

1. `tournament_participant_kicked` (персональное) → исключённый
2. `tournament_participant_kicked` (информационное) → все участники

### Замена участника

1. `tournament_participant_replaced` → старый участник
2. `tournament_participant_replaced` → новый участник
3. `tournament_participant_replaced` → все участники (изменение состава)

### Организатор вносит результат матча

1. `match_completed` → все участники
2. Если все матчи сыграны → `tournament_completed` → все участники

---

## Лента уведомлений в приложении

- Страница: `/notifications`
- API: `GET /api/v1/notifications`, `GET /api/v1/notifications/unread-count`
- При переходе по `link_url` открывается соответствующая страница (турнир или confirm-invite).
- Тип `tournament_waitlist_invited` направляет на экран подтверждения приглашения.
