# Ветка `staging`

Долгоживущая ветка для интеграции фич **до** продакшена. `main` остаётся стабильной линией под деплой в прод.

## Поток работы

1. **Новая фича** — ветка от `staging` (или от `main`, затем rebase на `staging` перед merge):
   ```bash
   git fetch origin
   git checkout staging
   git pull origin staging
   git checkout -b feat/my-feature
   ```

2. **Merge в staging** — через PR в `staging` (CI должен быть зелёным).

3. **Релиз в прод** — когда staging проверен, PR `staging` → `main` (или merge + push), затем обычный деплой с `main`.

## Синхронизация

- Периодически подтягивать `main` в `staging`, чтобы staging не уходил сильно вперёд от прода без согласования:
  ```bash
  git checkout staging
  git pull origin staging
  git merge origin/main   # или rebase по политике команды
  git push origin staging
  ```

## Деплой staging-окружения

**Бэкенд и payments:** отдельный стек на VPS (второй `docker-compose`, другие порты или поддомены `api-staging.*`, отдельная БД или копия) либо второй сервер. Миграции Alembic гоняйте на staging БД до прода.

**Фронт (Mini App):** обычно один URL в BotFather (продовый Vercel). Чтобы тестировать staging **не меняя ссылку в боте**, в продовой сборке фронта можно задать опциональные переменные — админ в профиле переключает «Staging API» (см. ниже).

**Vercel Preview** для ветки `staging`: отдельный URL мини-приложения — удобно для полного e2e, но тогда в BotFather либо временно меняют Web App URL, либо открывают превью по прямой ссылке.

## Переключатель в приложении (админы)

В **Профиле** у пользователей с ролью `admin` / `superadmin` показывается блок **«Staging API»**, если в **сборке** заданы обе переменные:

| Переменная | Пример | Назначение |
|------------|--------|------------|
| `VITE_STAGING_API_URL` | `https://api-staging.example.com` | Хост основного API **без** суффикса `/api/v1` |
| `VITE_STAGING_PAYMENTS_URL` | `https://payments-staging.example.com` | Хост сервиса payments **без** `/api/v1` |

После включения переключателя страница перезагружается; все запросы идут на staging. Флаг хранится в `localStorage` (`padelbook_admin_staging_api`).

**Обязательно на staging-бэкенде:** CORS должен разрешать origin вашего продового Vercel (и домен Telegram WebApp, если браузер шлёт его).

**Безопасность:** URL staging вшиты в клиентский бандл — используйте только для тестового API, не храните там продовые секреты; БД staging должна быть отделена от прода.

## CI и параллельные сборки

### GitHub Actions — workflow **CI**

В [.github/workflows/ci.yml](../.github/workflows/ci.yml) четыре независимых job'а (**frontend**, **backend**, **payments**, **bot**) **без** `needs:` — GitHub запускает их **параллельно** на одном пуше/PR.

- Пуш и PR обрабатываются для веток **`main`**, **`develop`**, **`staging`**.
- `concurrency` с `cancel-in-progress: true`: при новом пуше в ту же ветку предыдущий прогон CI отменяется, чтобы не копить очередь.

### Превью фронта на `staging` (Vercel)

Workflow [.github/workflows/deploy-frontend-vercel-staging.yml](../.github/workflows/deploy-frontend-vercel-staging.yml) при пуше в **`staging`** (если менялся `apps/frontend/**`) деплоит **preview** на Vercel (не production). Этот прогон идёт **параллельно** с job'ами CI на том же коммите.

В панели Vercel для **Preview** задайте переменные (например `VITE_API_URL` на staging API), отдельно от Production.

### Продакшен

Автодеплой **production** фронта, VPS backend/bot/payments по-прежнему только с ветки **`main`** (отдельные workflow). Если один коммит на `main` затрагивает несколько путей, соответствующие workflow **тоже стартуют параллельно** (разные файлы в `.github/workflows/`).

## Защита веток (рекомендация)

В GitHub: **Settings → Branches** — включить required reviews для `main` и по желанию для `staging`.
