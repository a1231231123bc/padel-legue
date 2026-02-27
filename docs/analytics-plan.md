# Аналитика — план визуализации данных

## Что визуализируем

### 1. Пользователи (users)
- Рост регистраций по дням/неделям (line chart)
- Распределение по уровням D- … C+ (donut/pie chart)
- Распределение по ролям (pie chart)
- Топ игроков по рейтингу, играм, win rate (leaderboard / bar chart)

### 2. Бронирования (bookings + booking_players)
- Динамика бронирований по дням (line/bar chart)
- Heatmap загруженности — день недели × час (какие слоты самые популярные)
- Статусы бронирований pending/confirmed/cancelled/completed (donut chart)
- Доход по дням/неделям/месяцам (area chart)
- Заполняемость — среднее кол-во игроков на бронирование vs capacity корта
- Средний чек

### 3. Корты (courts)
- Загруженность по кортам — % забронированных слотов (horizontal bar)
- Доход по кортам (bar chart)
- Рейтинг кортов (bar chart)

### 4. Турниры (tournaments + tournament_matches)
- Популярность форматов americano/mexicano/round_robin/… (pie chart)
- Статусы турниров (donut chart)
- Среднее кол-во участников на турнир
- Результаты матчей — распределение счётов, win rate по игрокам

### 5. Уведомления (notifications)
- Read rate — % прочитанных уведомлений
- Распределение по типам (bar chart)

## План реализации

### Этап 1 — Backend: API аналитики
- Новый роутер `/api/v1/analytics` (доступ только admin/superadmin)
- Эндпоинты:
  - `GET /analytics/users` — рост, распределение по уровням/ролям, топ игроков
  - `GET /analytics/bookings` — динамика, статусы, доход, heatmap слотов
  - `GET /analytics/courts` — загруженность, доход по кортам
  - `GET /analytics/tournaments` — форматы, участники, статусы
- Агрегация через SQL (GROUP BY, COUNT, SUM, date_trunc) — без тяжёлых вычислений на Python

### Этап 2 — Frontend: страница аналитики
- Библиотека графиков: Recharts (React + Tailwind)
- Новая страница `/admin/analytics` с табами или секциями
- KPI-карточки сверху (всего юзеров, бронирований сегодня, доход за месяц)
- Графики ниже
- Фильтры по периоду (неделя / месяц / всё время)

### Этап 3 — Полировка
- Loading states / скелетоны
- Респонсив для Telegram WebView
- Кэширование ответов в Redis (TTL 5–10 мин)
