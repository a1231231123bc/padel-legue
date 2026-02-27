# AI Agent Deployment Rules (PadelBook)

This file is mandatory for any AI agent that edits this repository.
Goal: do not break CI/CD, production deploy, or Telegram Mini App behavior.

## 1. Deployment topology (must understand first)

1. Frontend deploy:
- Workflow: `.github/workflows/deploy-frontend-vercel.yml`
- Trigger: push to `main` with changes in:
  - `apps/frontend/**`
  - `.github/workflows/deploy-frontend-vercel.yml`
- Target: Vercel production

2. Backend + Bot deploy:
- Workflow: `.github/workflows/deploy-vps-services.yml`
- Trigger: push to `main` with changes in:
  - `apps/backend/**`
  - `apps/bot/**`
  - `.github/workflows/deploy-vps-services.yml`
- Target: VPS (`systemd` services: `padel-backend`, `padel-bot`)

3. CI checks:
- Workflow: `.github/workflows/ci.yml`
- Runs frontend type-check/build, backend `ruff`, bot import check.

## 2. Non-negotiable safety rules

1. Never force-push to `main`.
2. Never rewrite git history on shared branches.
3. Never change GitHub secrets or hardcode secrets in code.
4. Never edit deploy workflows unless explicitly requested by the user.
5. Never commit unrelated local artifacts (`pnpm-lock.yaml` in repo root, temp files, screenshots, logs).
6. Always update changelog on every push:
- `CHANGELOG.md`
- `apps/frontend/src/lib/changelog.ts` (if user-facing frontend behavior changed)
- After updating changelog, output a suggested commit message in the chat (scope + summary, e.g. `feat(ui): hide nicknames in tournament participants; add profile name edit`)

## 3. Required pre-push checks (by changed area)

1. If frontend changed:
- Run in `apps/frontend`:
  - `pnpm run type-check`
  - `pnpm run build` (recommended for deploy-sensitive changes)

2. If backend changed:
- Run in `apps/backend`:
  - `ruff check .` (if available)
  - at minimum syntax check for modified files (`python -m py_compile ...`)

3. If bot changed:
- Run in `apps/bot`:
  - `python -m py_compile main.py config.py`

4. If API contract changed:
- Verify frontend API client (`apps/frontend/src/lib/api.ts`) is updated in same commit.

## 4. Commit hygiene rules

1. Commit only files related to the requested change.
2. Use clear commit message with scope:
- `fix(ui): ...`
- `feat(tournaments): ...`
- `fix(deploy): ...`
3. Keep commits small and reversible.

## 5. Post-push verification (mandatory)

1. Check that expected workflows started:
- CI
- Frontend deploy (only if frontend paths touched)
- VPS deploy (only if backend/bot paths touched)

2. Validate workflow result:
- all required jobs green
- no partial deploy state left unresolved

3. If deploy failed, do not leave branch in broken state:
- either fix-forward immediately
- or revert last commit

## 6. Failure protocol

1. First, identify exact failed step and root cause from logs.
2. Apply minimal fix (do not refactor unrelated code while incident is open).
3. Re-run via new commit only.
4. If production impact is ongoing, prioritize rollback commit over deep refactor.

## 7. Rollback policy

1. Rollback via `git revert <bad_commit>` only.
2. Do not use `reset --hard` on shared history.
3. After rollback push, verify workflows and service health again.

## 8. Telegram Mini App specifics (do not break)

1. Keep API base URL behavior consistent:
- frontend client appends `/api/v1` internally in `apps/frontend/src/lib/api.ts`
- `VITE_API_URL` must be host/base only (not `.../api/v1`)

2. Be careful with Telegram native buttons (`BackButton`, `MainButton`):
- always cleanup listeners on unmount
- avoid re-binding on unrelated state changes

3. Modals that must stay fixed in Telegram WebView should use portal (`document.body`) when needed.

4. Always support both light and dark themes:
- Use Telegram CSS variables (`--tg-theme-*`) and Tailwind `tg-*` tokens for colors.
- Never hardcode white/black text or backgrounds — use semantic tokens (`tg-text`, `tg-bg`, `tg-muted`, etc.).
- When using raw hex/rgb (e.g. for decorative elements), verify readability in both themes.
- Test or reason about both themes before committing any UI change.

## 9. Forbidden actions

1. Do not "quick fix" deploy by disabling checks.
2. Do not remove migrations to make CI pass.
3. Do not bypass typing/linting by deleting strict config.
4. Do not silently change product behavior outside the task scope.

---

If a request conflicts with these rules, ask the user explicitly before proceeding.
