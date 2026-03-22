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

## Деплой

Сейчас GitHub Actions деплоят с **`main`**. Отдельный **staging-окружение** (VPS preview, Vercel preview branch) нужно подключать отдельно — см. issue/задачу на настройку workflow под ветку `staging`.

## Защита веток (рекомендация)

В GitHub: **Settings → Branches** — включить required reviews для `main` и по желанию для `staging`.
