# Changelog

All notable changes to this project are documented in this file.

## 1.33.16 - 2026-03-12

### Changed
- CI: runs on **`staging`** (push + PR) alongside `main`/`develop`; `concurrency` cancels superseded runs on the same branch.
- Docs: [docs/staging.md](docs/staging.md) explains that CI jobs (frontend, backend, payments, bot) already run **in parallel**.

### Added
- GitHub Actions: **Deploy Frontend Preview (Vercel, staging)** — on push to `staging` with `apps/frontend/**` changes, deploys a Vercel **preview** (parallel to CI on the same commit).

## 1.33.15 - 2026-03-12

### Added
- Admin: optional **Staging API** toggle in Profile when `VITE_STAGING_API_URL` and `VITE_STAGING_PAYMENTS_URL` are set in the frontend build — same Mini App URL, requests go to staging backend.
- [docs/staging.md](docs/staging.md): how to deploy staging and configure Vercel env vars.

## 1.33.14 - 2026-03-12

### Added
- Git branch `staging` for integrating features before production; workflow documented in [docs/staging.md](docs/staging.md).

## 1.33.13 - 2026-02-27

### Added
- Community announcement: при полной записи после списка участников (через пустую строку) показывается блок «📋 Waiting list:» с участниками листа ожидания.

## 1.33.12 - 2026-02-27

### Fixed
- «Оплачено» в ЛС: теперь работает при записи через приложение. Отправляется pay-or-decline DM при join из приложения, редактируется после оплаты. Fallback: при отсутствии сообщения для редактирования отправляется новое «Оплачено».

## 1.33.11 - 2026-02-27

### Added
- Отмена турнира: уведомление в ЛС всем участникам; при платном участии — возврат на баланс в приложении.

## 1.33.10 - 2026-02-27

### Added
- После оплаты турнира: личное уведомление в ЛС меняется — текст «✅ Оплачено!», одна кнопка «Посмотреть детали».

## 1.33.9 - 2026-02-27

### Changed
- Community announcement: bold bot CTA — must start bot for notifications, payment, profile edit, and registration management.
- DM after join and waitlist promo: added venue (📍) to notification text. Venue is now a clickable maps link when court has maps_url.
- Community announcement: when organizer adds participants manually (or kick/replace/leave), the announcement message in chat is updated with the new participant list.

### Fixed
- Join callback: participant names now appear correctly in announcement message (fresh DB query instead of session cache).
- DM Pay button: uses web_app when WEBAPP_URL is set — initData passed correctly, payment works. Added tournament_pay_* start param to auto-open payment modal.

## 1.33.8 - 2026-03-11

### Changed
- Лист ожидания: запрос оплаты только при переводе в основной список. В листе — «Вы в листе ожидания, пришлём уведомление». При переводе — pay-or-decline как при прямой записи.

## 1.33.7 - 2026-03-11

### Added
- DM после записи: две кнопки «Отказаться» и «Оплатить». Улучшено сообщение (дата, время, взнос, краткая инструкция).
- Действие «Выйти из турнира» в меню ⋮ — доступно участникам (в т.ч. когда главная кнопка «Оплатить»).
- Bot: обработчик decline callback — при нажатии «Отказаться» вызывается leave-from-callback.

## 1.33.6 - 2026-03-11

### Added
- Split registration and payment: "Записаться" in chat adds participant inline (callback), no app open. User gets DM with "Оплатить" link. App supports both flows: join+pay or pay-only when already joined via callback.
- Organizer: clock icon (⏱) next to participants who haven't paid yet in tournaments with a fee.

### Changed
- Community announcement: callback button instead of url — bot handles tap, adds participant, edits message, sends DM.

## 1.33.5 - 2026-03-11

### Changed
- Community announcement: header, date, venue, price, levels, progress bar, "Участники" — now bold (HTML). Labels "Когда:", "Локация:" etc. removed for cleaner look.

### Fixed
- Community announcements: restore `url` button (t.me link). `web_app` is rejected by Telegram in groups—messages now deliver again.

## 1.33.4 - 2026-03-11

### Changed
- Community announcement: new format — "🎾 Открыта запись на игру!", When/Location/Fee/Level blocks, progress bar, participant names list, description, CTA "Нажмите кнопку «Записаться»". Empty slots show "Будь первым! 🏆".

## 1.33.3 - 2026-03-11

### Added
- Community chat: bot posts to the specific topic where /link was used — added `community_chat_thread_id` so announcements go to the right forum thread.
- Community announcement: new format — bold header "Записывайтесь на игру!", date/time with Russian month (e.g. 13 марта), venue as map link when court has maps_url, progress bar, numbered slots.

## 1.33.2 - 2026-03-11

### Fixed
- Tournament and court descriptions: preserve line breaks — added `whitespace-pre-line` so `\n` in descriptions render correctly.
- Profile community chat block: added "Открыть чат" link to the linked group (t.me/c/… for supergroups).

## 1.33.1 - 2026-03-11

### Fixed
- Bot /link: improved error message when BOT_SECRET is not configured — now tells admin to set it in both bot and backend env.
- Bot .env.example: BOT_SECRET aligned with backend example for consistent setup.

## 1.33.0 - 2026-03-11

### Added
- Admin: courts management page — list all courts, edit (name, maps_url, is_active), delete. Delete blocked if court has existing bookings.

## 1.32.0 - 2026-03-11

### Added
- Анонсы турниров в чат комьюнити: организатор может добавить бота в группу, отправить `/link`, и при открытии регистрации на его турниры анонс будет публиковаться в этот чат. В профиле организатора — блок «Чат для анонсов» с инструкцией и кнопкой отвязать.

## 1.31.0 - 2026-03-11

### Added
- При запуске Social Games турнира можно указать номера кортов для каждой группы участников. По умолчанию — 1, 2, 3… По выбору организатора можно указать любые номера (например, корты 2, 4, 5) — матчи распределяются именно на эти корты.

## 1.30.0 - 2026-03-11

### Added
- Admin: full payments page with status/type filters, pagination, KPI summary.
- Backend: `GET /api/v1/admin/payments` with filtering (status, type), pagination, user/tournament joins.
- "Все →" link in dashboard recent payments section navigates to full payments page.
- Clickable user names and tournament titles in payment rows.

## 1.29.0 - 2026-03-11

### Security
- Removed unprotected `/admin/reset` endpoint that could wipe all wallets.
- Added admin-only authorization on `/refund` endpoint.
- Added organizer ownership check on `/cancel` endpoint.
- Capped refund/cancel amounts to `<= payment.amount` to prevent wallet inflation.
- Tournament checkout now validates amount against real tournament price from DB.
- Webhook HMAC verification enforced in production (rejects if secret not set).
- Webhook IP allowlist now blocks (not just logs) unknown IPs in production.
- Added `auth_date` replay protection on Telegram initData (24h expiry).
- Safe parsing for dev bypass headers (no more 500 on invalid input).
- Stack traces no longer leaked in API responses in production.
- Docker containers now run as non-root user (`appuser`).
- Added `.dockerignore` for payments service.
- Added security headers (X-Frame-Options, Permissions-Policy) to nginx and Vercel.
- Added nginx rate limiting (30r/s API, 10r/s webhooks).
- Added nginx routing for `/api/v1/wallet/` to payments service.
- Added ownership check on `get_payment_status` (only payer can poll).
- Added `max_length` constraints on tournament, booking, and score schemas.
- Added `SELECT FOR UPDATE` on refund/cancel to prevent race conditions.

## 1.28.0 - 2026-02-28

### Added
- Admin: player profile dashboard — click any player in top list or tournament participants to view full stats.
- Backend: `GET /api/v1/admin/users/:id/dashboard` — tournaments, bookings, payments, wallet, summary.
- Frontend: `AdminUserDashboardPage` with profile card, stats grid, financial summary, tournament/payment/wallet history.
- Top players in main dashboard and participants in tournament dashboard are now clickable → player profile.

## 1.27.0 - 2026-02-28

### Added
- Admin Dashboard: beautiful analytics page with real-time metrics (users, tournaments, payments, courts, bookings).
- Charts: user growth (area), tournament activity (bar), tournaments by status/format (pie), player level distribution.
- KPI cards: total users, tournaments, payments, wallets, bookings, notifications with weekly deltas.
- Payment overview: GMV, average check, refunds, Ziina fees, wallet stats.
- Top players leaderboard and recent tournaments/payments tables.
- Auth: login via Telegram user ID with admin role verification.
- Backend: `GET /api/v1/admin/dashboard` endpoint aggregating stats from all tables including payments/wallets (shared DB).

## 1.26.15 - 2026-02-27

### Fixed
- Кнопка «Назад» в Telegram на странице Ziina теперь работает: при нажатии пользователь возвращается на страницу «Оплата отменена» и может перейти к турниру (исправлено сохранением ziina-redirect в истории).

## 1.26.14 - 2026-02-27

### Fixed
- Частичная оплата турнира: при переиспользовании существующего intent Ziina теперь проверяется соответствие суммы (card_amount). Если баланс изменился и сумма в intent не совпадает, создаётся новый платёж с корректной суммой.

## 1.26.13 - 2026-02-27

### Fixed
- Страница Ziina: кнопка «Назад» вверху теперь ведёт на страницу отмены, как и кнопка «Back» на странице Ziina (через промежуточную страницу редиректа).

## 1.26.12 - 2026-02-27

### Fixed
- Страницы «Оплата отменена» и «Ошибка оплаты»: кнопки «Назад» и «Вернуться в приложение» выполняют переход на страницу турнира внутри приложения, а не открытие в новом окне.

## 1.26.11 - 2026-02-27

### Fixed
- Кнопка «Оплатить» при частичной оплате отображает только оставшуюся сумму (например, «40 AED» вместо «160 AED»).

## 1.26.10 - 2026-02-27

### Changed
- Частичная оплата турнира (баланс + карта): списание с кошелька происходит только после успешной оплаты картой, а не до перехода на Ziina.

## 1.26.8 - 2026-02-27

### Fixed
- Частичная оплата турнира: при отмене или ошибке оплаты картой сумма с кошелька возвращается на баланс пользователя.

## 1.26.7 - 2026-02-27

### Added
- Карточки матчей: без фона, только рамка; слева имена первой пары, справа — второй; отображение уровней участников.
- Подсветка зелёной рамкой корта, если пользователь участвует в матче.

### Fixed
- Кнопка «Присоединиться» скрывается при открытой модалке добавления участника.

## 1.26.6 - 2026-02-27

### Changed
- Профиль: пункты «Уведомления» и «О приложении» отображаются только администраторам.

## 1.26.5 - 2026-02-27

### Added
- Добавление участника вручную: модалка с выбором уровня (D- / D / D+ / C- / C / C+).

### Fixed
- Иконка удаления (X) добавлена в строку организатора — организатор может выйти из турнира при полном составе.

## 1.26.4 - 2026-02-27

### Added
- Social Games: вкладка «Матчи» — показывает только распределение на первую игру.
- Social Games: «Запустить турнир» вместо «Закрыть регистрацию» — при запуске генерируется первая игра (уровневые пары по кортам).
- Первая игра: участники сортируются по уровню, корт 1 — сильнейшие, последний корт — слабейшие; внутри корта пары примерно равные (1+4 vs 2+3).
- Турнир автоматически переходит в «Завершён» через 2 часа после запланированного времени начала (проверка при открытии турнира).

### Changed
- Social Games: после первой игры пары формируются самими игроками.
- Распределение на первую игру выполняется при нажатии «Запустить турнир» (переход registration → active).

## 1.26.3 - 2026-02-27

### Fixed
- Tournament join: main "Присоединиться" button (MainButton) is hidden when payment modal is shown.
- Payment modal: no layout jump when opening — MainButton hides before modal appears; modal animates with slide-up.
- Payment success: user now correctly added to participants; in-app navigation instead of reopening Mini App.
- MainButton no longer appears on Ziina payment page (removed setState before redirect that caused re-render).

### Added
- New tournament format: social_games (Social Games).
- Payment modal: shows wallet balance when available; indicates when payment will be deducted from balance instead of card.

### Changed
- Payment status API: added `tournament_id` for tournament payments; `booking_id` now optional.
- Payment modal: all amounts on left; block with sums has border for light theme visibility; divider matches app separators.
- Leave tournament confirm: "Оплата будет зачислена на ваш баланс в приложении."; line break after question.
- MainButton "Присоединиться" shown only on tournament detail page; hidden on payment flow and result pages.
- Tournament detail: removed "Матчи" and "Таблица" tabs; only "Участники" shown. App focus is on gathering participants.
- "Запустить турнир" replaced with "Закрыть регистрацию" — sets tournament to completed directly (no matches generated).
- Removed "Завершить турнир" button (was for active tournaments with all matches completed).
- New backend endpoint `POST /tournaments/:id/close-registration` (registration → completed, no match generation).
- Tournament list: show "Отменен" badge (red) for cancelled tournaments; organizer can delete them via swipe.
- New tournaments default to format "Social Games" (previously round_robin).

## 1.26.2 - 2026-03-02

### Changed
- All dates in UI now use dd/mm/yyyy format (tournament list, detail, bookings, notifications, changelog).
- Tournament creation: removed format selector (Americano, Mexicano, etc.) and format settings; new tournaments default to round_robin.
- Onboarding level pick: hide level labels (D-, D, C+...), show only descriptions ("Никогда не играл", "Знаю правила...", etc.).

### Added
- Seed: 3 payment test tournaments (50, 100, 150 AED) for mkurmacheva.

## 1.26.1 - 2026-02-28

### Fixed
- Payment error handler now shows HTTP status code and server detail for faster debugging.
- Tournament join is now non-blocking: if join call fails after payment, payment still proceeds.
- Separated payment and join error handling to avoid masking the real error source.
- Fixed `ziina_intent_id="pending"` unique constraint violation — now uses UUID placeholder.
- Stale pending payment records are auto-cleaned on retry.
- Tournament checkout/refund handlers now return detailed exception info on 500.
- Removed ForeignKey("bookings.id") from Payment model — payments service doesn't own bookings table, causing NoReferencedTableError at runtime.

## 1.26.0 - 2026-02-28

### Added
- Ziina payment integration — pay for tournament participation via hosted payment page.
- Payment modal after joining a paid tournament (shows price, redirects to Ziina).
- Payment result pages: success, cancel, failure with navigation back.
- Payments API client (`VITE_PAYMENTS_URL`) for communication with payments microservice.

## 1.25.2 - 2026-02-27

### Added
- Organizer badge (иконка короны + «организатор») when organizer is in participant list; shown on second line under name.
- "Участвую" label in tournament list when current user is registered.
- Real-time participant list updates: poll every 12s on tournament detail and tournaments list (when tab visible).

### Changed
- Tournament list: "Лист ожидания" instead of "Мест нет" when full; correct plural "Осталось N место/места/мест" when spots available.
- List refreshes on join/leave/kick/add/confirm/decline so spots count stays accurate.
- Invite notification "Подтвердить" opens confirm-invite screen directly (in-app + Telegram deep link).
- Participant numbers always 01, 02, 03, 04 in display order (sorted by level, numbers assigned after sort).

## 1.25.1 - 2026-02-27

### Changed
- Invite confirmation moved to separate screen: `/tournaments/:id/confirm-invite` with dedicated "Да, участвую" / "Нет, отказываюсь" buttons.

## 1.25.0 - 2026-02-27

### Added
- Tournament waitlist: when a tournament is full, users can join a waitlist instead of being rejected.
- When a confirmed participant leaves or is kicked, the first waitlisted user receives an invitation notification.
- Invited user must confirm or decline participation in the app; on decline, the next waitlisted person is invited.
- New endpoints: POST /tournaments/{id}/waitlist/confirm, POST /tournaments/{id}/waitlist/decline.
- Frontend: "В лист ожидания" button when tournament is full; confirmation banner for invited users; waitlist section in participant list.
- Migration 0013: adds `status` and `waitlisted_at` fields to `tournament_participants`.

## 1.24.1 - 2026-02-27

### Changed
- Onboarding: Back button uses Telegram BackButton API (same as other screens).
- Onboarding result step: added "Пройти опрос заново" button to retake survey if level is unsatisfactory.

## 1.24.0 - 2026-02-27

### Added
- Profile: "Удалить аккаунт" menu item with confirmation dialog.
- DELETE /users/me endpoint: removes user and all associated data (bookings, tournament participations, notifications, etc.).

### Changed
- After account deletion, app clears localStorage and reloads; user can re-register on next open (sees onboarding if games_count=0).

## 1.22.11 - 2026-02-27

### Changed
- Participant list: numbers 2× paler (opacity-35), larger gap right of number, level font-extrabold, more space between icon buttons.

## 1.23.0 - 2026-02-27

### Added
- Level onboarding: new users see a full-screen flow to set their padel level on first launch.
- Two paths: "Знаю свой уровень" (direct picker) or "Помогите определить" (single-question survey with auto-result).
- Level saved via existing PATCH /users/me; onboarding state persisted in localStorage.

## 1.22.10 - 2026-02-27

### Changed
- Participant list: numbers 90% row height, smaller gap, gray icons, red X instead of trash, bold level.
- AGENTS.md: added rule to support both light and dark themes in UI.

## 1.22.09 - 2026-02-27

### Changed
- Participant list: white filled icons (no bg), name · level, divider starts at name, simplified autoFocus for name edit.

## 1.22.08 - 2026-02-27

### Changed
- Participant list: numbers 2x name size (decorative); name · level; icon buttons same size, filled (accent bg).

## 1.22.07 - 2026-02-27

### Changed
- Participant list: flat style matching reference (large gray numbers, no colored circles, thin separators, white names, chat icon).
- Profile name edit: input focuses and shows keyboard on open; removed hint text.

## 1.22.06 - 2026-02-27

### Changed
- Tournament participants: replaced text avatars with registration numbers (01, 02, 03); monospace font, semi-transparent.
- Tournament participants: sorted by level (strongest first: C+ → D-).
- Profile name edit modal: Save button made prominent (full-width, primary); added hint "Нажмите «Сохранить»...".

## 1.22.05 - 2026-02-27

### Changed
- Profile name edit: replaced inline edit with modal dialog; Save and Cancel buttons.
- Backend: Telegram first_name/last_name used only on first user creation; existing users keep their edited name (username/photo still synced from Telegram).

## 1.22.04 - 2026-02-27

### Changed
- Tournament participants list: removed photos, use text avatars (1–2 initials) with varied muted colors (8 shades); color derived from first letter of initials; white text; works in both themes.

## 1.22.03 - 2026-02-27

### Added
- AGENTS.md: after updating changelog, agent must output a suggested commit message in the chat.

## 1.22.02 - 2026-02-27

### Changed
- Tournament participants list no longer displays nicknames (@username).
- Profile: added ability to edit display name with a pencil icon next to the name; inline edit on click.

## 1.22.01 - 2026-02-26

### Added
- Added repository-level `/AGENTS.md` with strict deployment guardrails for AI agents:
  - CI/CD topology and triggers,
  - mandatory pre-push checks,
  - post-push verification,
  - rollback/failure protocol,
  - Telegram Mini App safety rules.

## 1.22.00 - 2026-02-26

### Changed
- Tournament participants moderation simplified: removed "Replace participant" action in UI and switched to direct "Remove from tournament" action with confirmation.

## 1.21.99 - 2026-02-26

### Added
- Organizer/admin can manually add participants to own tournaments before start (`draft`/`registration`) using Telegram username or free-form name.
- New backend endpoint: `POST /api/v1/tournaments/{id}/participants/manual`.
- If username does not exist in DB, a manual placeholder user is auto-created and added to participants list.

### Fixed
- Telegram notifications are now sent only to real Telegram accounts (`telegram_id > 0`), so manual placeholder users do not break bot delivery.

## 1.21.98 - 2026-02-26

### Fixed
- Tournaments list cards no longer reduce opacity on tap, so swipe-delete background does not bleed through while opening a tournament.
- Create tournament `Дата`/`Время` row was rebuilt with a stable grid layout to prevent iOS date input overflow into the right screen edge.
- Tournament details `MainButton` no longer flickers when opening `...` menu (primary action is memoized and not recreated on each menu toggle).
- Join-by-code modal on tournaments page is rendered via portal to `document.body` and no longer shifts/flies away in Telegram WebView.
- Notifications screen back navigation is forced to return to profile (including browser/system back fallback).

## 1.21.97 - 2026-02-26

### Fixed
- Tournament details header actions row alignment now matches tournaments list header (removed extra `mt-1` offset on right action buttons).

## 1.21.96 - 2026-02-26

### Changed
- Tournaments sticky header top now transitions smoothly with scroll from `var(--tg-content-top-padding)` to `0` (no jump between normal and pinned tabs states).

## 1.21.95 - 2026-02-26

### Changed
- Reduced sticky tabs bottom padding on tournaments screen by tightening sticky-state vertical paddings (`py-1`, `mb-0`) and removing outer sticky container bottom padding in pinned state.

## 1.21.93 - 2026-02-26

### Changed
- Tournaments list header alignment refined: removed baseline alignment from header row and `...` button (`items-center` + no `self-baseline`).
- Tournaments list sticky header top offset returned to `top: 0`.
- Home: `Мой следующий турнир` top spacing increased to `16px`.
- Home: hidden `Все турниры` button when there are no open tournaments in the section.

## 1.21.94 - 2026-02-26

### Changed
- Tournaments tabs bottom spacing fixed to `8px` (`mb-2`).
- Extra visual gap was moved from tabs to the beginning of tournaments content (`pt-1` on skeleton/list/empty state containers).

## 1.21.92 - 2026-02-26

### Changed
- Tournaments list fixed header now respects top safe-area offset (`--tg-content-top-padding`).
- Home `Мой следующий турнир` block top spacing adjusted to `4px`.

## 1.21.91 - 2026-02-26

### Changed
- Removed trophy icon from `Турниры` page header title.
- Refined sticky tabs vertical padding in tournaments list header so tabs no longer stick to the top edge.

## 1.21.90 - 2026-02-26

### Changed
- Tournament list skeleton layout was aligned with the actual list row structure to prevent loading-state jumps.
- Tournaments header alignment was refined: trophy icon scaled to title and `...` button aligned to title baseline.
- Create tournament step tab labels were renamed to more product language (`Параметры`, `Площадка`, `Публикация`).
- Sticky tabs state on tournaments list now uses equal top/bottom vertical spacing.
- Home screen: `Мой следующий турнир` top spacing set to `24px`; player level avatar badge was enlarged and overlaps avatar slightly more.

## 1.21.89 - 2026-02-26

### Changed
- Added top spacing for sticky-only tabs state on tournaments list header.
- Removed border from Home page `Все турниры` button while keeping other styles unchanged.

## 1.21.88 - 2026-02-26

### Changed
- Tournament creation flow UI was cleaned up: removed heavy section backgrounds/borders and switched to spacing/divider-based grouping.
- Kept only input-level affordances while simplifying large container surfaces for a cleaner, lighter layout.

## 1.21.87 - 2026-02-26

### Changed
- Home header user block updated:
  - player level is now displayed as avatar badge (same pattern as tournament participants list),
  - avatar size increased to better fill header row height.

## 1.21.86 - 2026-02-26

### Changed
- Redesigned and restructured tournament creation screens using the same UI language as Home/Profile/Tournaments/Details:
  - step navigation switched to text tabs with active underline,
  - form content grouped into clearer section cards with consistent spacing rhythm,
  - venue source switch restyled to text-tab pattern,
  - controls and summary blocks aligned to shared border/surface rules.

## 1.21.85 - 2026-02-26

### Changed
- Added short entry skeleton on tournaments tab open to hide initial list reflow when navigating from other tabs.
- Increased spacing after "Мой следующий турнир" / hero card on Home to `32px` for cleaner vertical rhythm.
- Tournaments page title size was aligned with tournament title typography on details page.

## 1.21.84 - 2026-02-26

### Fixed
- Removed extra top padding in tournaments list header to align title and action button positions with tournament details page and eliminate visual jump on navigation.

## 1.21.83 - 2026-02-26

### Changed
- Home screen `Ближайшие турниры` section now matches tournaments list presentation exactly: chat-list rows, same separators, and matching skeleton layout.

## 1.21.82 - 2026-02-26

### Changed
- Tournament details tabs were restyled to match tournaments list tabs: text-only mode, active brand text, and 2px active underline.

## 1.21.81 - 2026-02-26

### Changed
- Increased vertical spacing around tournaments list separators by additional 4px (now 8px top/bottom).

## 1.21.80 - 2026-02-26

### Changed
- Tournaments list tabs were simplified to text-only style (no gray capsule background).
- Active tab now uses brand-colored text with a thin brand underline.

## 1.21.79 - 2026-02-26

### Changed
- Tournament list rows now use explicit page background color (`--tg-bg`) instead of transparent fill for consistent theme rendering.

## 1.21.78 - 2026-02-26

### Changed
- Tournaments list separators are now symmetrical (`4px` vertical and equal horizontal insets on both sides).
- Tournament card meta line now renders price inline after levels with dot separator (`Формат • Уровни • Цена`).

## 1.21.77 - 2026-02-26

### Changed
- Tournaments screen list refactored to Telegram chat-list style: transparent rows without card backgrounds/borders.
- Added thin inset separators between tournament rows (matching profile menu divider style).
- Tournament list skeletons were aligned to the same list-row pattern to avoid layout jumps on loading.

## 1.21.76 - 2026-02-26

### Changed
- Unified vertical spacing between tournament cards on Home and Tournaments screens by aligning list container gap values.

## 1.21.75 - 2026-02-26

### Changed
- Tournament list card: format/levels row typography is now aligned with venue row style for consistent visual hierarchy.

## 1.21.74 - 2026-02-26

### Changed
- Unified vertical spacing rhythm on core screens to the shared 4/8/12/16/24 scale.
- Normalized oversized gaps/paddings in create tournament, submit score, profile stats, and tournament details info sections.
- Verified frontend production build (`pnpm run build`) after spacing normalization.

## 1.21.73 - 2026-02-26

### Fixed
- Fixed frontend build crash in `apps/frontend/src/pages/TournamentDetailPage.tsx`: guarded participants divider condition with optional chaining to avoid `TS18048` (`currentTournament.participants` possibly undefined).
- Verified local frontend production build (`pnpm run build`) passes after the fix.

## 1.21.72 - 2026-02-26

### Changed
- Added tournament edit flow for organizers: `PATCH /tournaments/{id}` + UI action `Редактировать` in `...` menu.
- Tournament create form is now reusable for edit mode (`/tournaments/:id/edit`) with prefilled values.
- Participants in tournament responses are now returned in registration order (FIFO).
- Tournament details participants list redesigned to Telegram-like chat rows (no card background, inset separators).
- Participant row actions updated: replace action switched to icon; added organizer quick-action to open participant Telegram chat.
- Home screen `Мой следующий турнир` block updated: inline countdown (`через ...`), trophy watermark, and list-card meta structure.
- Home `Ближайшие турниры` now reuses the same tournament cards and skeletons as `/tournaments`.
- Tournament list card refined: status labels (`Активен` / `Завершен`) and inline price with format/levels row.
- Tournament details tabs aligned with list tab behavior for better light-theme active-state contrast.
- Telegram MainButton bottom bar on tournament details now matches page background color.
- Unified circular action button sizing and icon weight in tournament headers and participant actions.

## 1.21.51 - 2026-02-26

### Fixed
- Improved active tab visibility in tournaments sticky header on light theme by using explicit theme-aware contrasting background tint.

## 1.21.50 - 2026-02-26

### Changed
- Active tab in tournaments list now uses explicit secondary background fill for clearer selected-state contrast.

## 1.21.49 - 2026-02-26

### Changed
- Tournaments list header collapse animation is now smooth: title and `...` action fade/slide upward with scroll progress instead of abrupt hide.
- Header now transitions to tabs-only mode progressively as the page scrolls.

## 1.21.48 - 2026-02-26

### Fixed
- Sticky header state detection on tournaments list is now robust across Telegram clients: scroll is tracked from both `main` container and `window/document`.
- Tabs-only sticky mode now activates reliably when scrolling starts.

## 1.21.47 - 2026-02-26

### Changed
- Tournaments list header now collapses on sticky state: after scroll start, only tabs remain visible; title and `...` actions button are hidden.
- Added auto-close for actions menu when header switches into sticky-tabs-only mode.

## 1.21.46 - 2026-02-26

### Changed
- Tournaments list fixed header now keeps transparent background at top and switches to translucent blurred background only after scroll starts.
- Top header and bottom navigation now use consistent semi-transparent blurred surfaces based on Telegram `secondary-bg` color for both themes.

## 1.21.45 - 2026-02-26

### Changed
- Unified fixed header and bottom navigation surfaces to the same Telegram theme color token.
- Both top and bottom fixed panels now use `--tg-theme-secondary-bg-color` background and `--tg-theme-section-separator-color` borders for consistent light/dark appearance.

## 1.21.44 - 2026-02-26

### Changed
- Tournaments list cards no longer show inline CTA buttons (`Записаться` / `Скоро`).
- Price block is now rendered only when actual price exists; fallback text `Цена уточняется` removed.

## 1.21.43 - 2026-02-26

### Changed
- Tournaments list fixed header now uses translucent blurred background based on Telegram theme background color.
- Header background is dynamically converted to rgba for consistent glass effect in both light and dark themes.

## 1.21.42 - 2026-02-26

### Changed
- Tournaments list cards redesigned into 4-zone structure: header (date/time + slots), title, meta (location + format/level), action (price + CTA).
- CTA states updated: `Записаться`, `Мест нет` (disabled), `Скоро` (draft/not open); CTA moved to bottom-right with min height 44px.
- Slots indicator switched to text-only (`Осталось N мест`) with color coding (green/yellow/red) and progress bar removed.
- Chips removed from tournament cards; format and level now shown as inline text (`Американо · D-/C+`).
- Price moved to action zone with fallback text `Цена уточняется`.
- Loading state now uses skeleton cards; empty states split into `Нет турниров` and `Нет доступных турниров`.

## 1.21.41 - 2026-02-26

### Changed
- Tournaments list header fixed-state visuals refined: removed top offset gap, removed static bottom border, added light shadow only after scroll start.
- Tournaments list tabs refined: inactive tabs no longer have outline; active tab now highlights only with background fill.

## 1.21.40 - 2026-02-26

### Changed
- Tournaments list header (title + tabs) upgraded to strict sticky mode (`top: -1px`, `z-index: 100`).
- Sticky header now uses explicit Telegram theme background (`var(--tg-theme-bg-color, #000000)`) to prevent content bleed-through.
- Added `IntersectionObserver`-based pinned-state handling: header gets `.is-pinned` visual separation (light bottom border/shadow) when attached.

## 1.21.39 - 2026-02-26

### Changed
- Tournament creation now requires a mandatory participation price in AED.
- Frontend create form includes required `Цена участия (AED)` field with validation (`> 0`).
- Backend create validation now enforces `format_settings.participation_price_aed` and returns 400 if missing/invalid.
- Tournament format settings normalization now persistently includes `participation_price_aed`.

## 1.21.38 - 2026-02-26

### Changed
- Tournament cards in list redesigned to stronger top-down reading hierarchy:
  - top row now emphasizes date/time on the left and status badge on the right;
  - tournament title is the main visual anchor;
  - location moved under title with one-line truncation and map pin icon.
- Replaced plain meta text with compact chips for format, level range (`D- / C+` style), and participation price.
- Card footer switched to occupancy indicator: progress bar + `X / Y занято`, removing avatars and extra participant text noise.
## 1.21.36 - 2026-02-26

### Changed
- Home screen header redesigned: welcome text, large user name, and level badge near the name with right-aligned avatar.
- Home hero is now dynamic:
  - shows "Мой следующий турнир" with name/date/time/location when user is registered to an upcoming tournament;
  - otherwise shows platform promo hero with trophy background graphic.
- "Ближайшие турниры" feed now strictly shows only upcoming tournaments in `registration` status, sorted by nearest date/time.
- Tournament cards in home feed now use registration outline badge and compact metadata row (format/date/time) with micro-icons.

## 1.21.35 - 2026-02-26

### Changed
- Tournament details: `Выйти из турнира` MainButton restyled as a proper secondary action using Telegram theme secondary background + primary text for better contrast in both themes.
- Tournaments list: swipe-left delete is less sensitive (higher drag/open thresholds) to reduce accidental swipes while scrolling.

## 1.21.34 - 2026-02-25

### Changed
- Tournaments list tabs redesigned in Telegram latest folder style with translucent glass background.
- All tab labels now use theme text color; active tab uses a soft background substrate.
- Tournaments list header (title + tabs) is now sticky on scroll with glass translucent background.

## 1.21.32 - 2026-02-25

### Changed
- Tournament creation now includes participant level range (`min_level` / `max_level`).
- Added backend support for level range in tournaments model/API and create validation (`min_level <= max_level`).
- Added DB migration `0011_tournament_level_range` with defaults `D-` .. `C+`.
- Tournament level range is now displayed on tournament cards and tournament details screen.

## 1.21.33 - 2026-02-25

### Changed
- Bottom navigation is now hidden on tournament creation screen (`/tournaments/create`).

## 1.21.31 - 2026-02-25

### Changed
- Tournaments list tabs now have transparent container background.
- Active tab style updated to accent outline + accent text.

## 1.21.30 - 2026-02-25

### Changed
- `Я учавствую` tab now excludes `cancelled` tournaments.
- Reverted tournaments list tabs styling back to pill/segmented style.

## 1.21.29 - 2026-02-25

### Changed
- Added icon for `Создать` action in tournaments `...` menu to align with menu item icon style.

## 1.21.28 - 2026-02-25

### Changed
- Tournaments list tabs restyled to match tournament details tabs.
- Removed pills background/border styling from tabs block.
- Active tab now has accent text and bottom accent underline; inactive tabs keep muted text.

## 1.21.27 - 2026-02-25

### Changed
- Tournament status labels now use translucent colored badges by status (draft/registration/active/completed/cancelled).
- Status badge colors are theme-aware for light and dark modes via dedicated status color tokens.
- Applied unified status badges on both tournaments list and tournament details screen.

## 1.21.26 - 2026-02-25

### Changed
- Added hard delete for tournaments (`DELETE /api/v1/tournaments/{id}`) for organizer/admin, only for `draft` and `cancelled` statuses.
- Tournament details (`...` menu): added `Удалить турнир` action for organizer on `draft/cancelled` tournaments.
- Tournaments list: organizer can delete own `draft/cancelled` tournaments with swipe-left card action.

## 1.21.25 - 2026-02-25

### Fixed
- Tournament details crash fixed by restoring valid React hooks order (MainButton `useEffect` is now called consistently on every render).
- Main action/MainButton logic now safely handles loading and missing tournament states without breaking the page.
- Added null-guards for share/copy handlers to prevent runtime errors during transitional states.

## 1.21.24 - 2026-02-25

### Changed
- Tournaments list: `Join by code` flow moved from inline row into modal dialog.
- Join modal now opens from actions menu and includes backdrop + card layout.
- Existing join behavior preserved: 8-char code input, submit button, close by backdrop or `X`.

## 1.21.23 - 2026-02-25

### Fixed
- Tournament details blank-screen crash fixed by hardening Telegram button initialization.
- Added full safe guards around both Telegram APIs used on this screen:
  - native `BackButton` in `PageHeader`
  - native `MainButton` in tournament details.
- Initialization and cleanup now avoid unsafe access paths and handle partial Telegram WebApp API implementations.

## 1.21.22 - 2026-02-25

### Changed
- Tournaments list header now has a `...` actions menu.
- Moved actions into the menu:
  - `Создать`
  - `Войти по коду турнира`
- Removed standalone inline button for `Войти по коду турнира`; code input opens from actions menu.

## 1.21.21 - 2026-02-25

### Changed
- Create tournament: date input now enforces local `today` minimum and blocks moving forward/creating when selected date is in the past.
- Tournaments list: items are sorted by nearest upcoming first (future first, then past).
- Tournaments list: added `Мои` tab as the first tab when user has joined/organized tournaments.
- Tournaments list: renamed `Запланированные` tab to `Черновики`.

## 1.21.20 - 2026-02-25

### Fixed
- Hardened Telegram native button integration on tournament details:
  - stabilized `MainButton` setup/cleanup with strict method checks and guarded calls.
- Hardened `PageHeader` Telegram `BackButton` integration:
  - added method availability checks and safe try/catch around show/onClick/offClick/hide.
- Prevents blank tournament details screen on Telegram clients with partial WebApp API support.

## 1.21.19 - 2026-02-25

### Fixed
- Tournament details blank screen issue after MainButton integration:
  - hardened MainButton setup in guarded `try/catch`;
  - added strict capability checks before using MainButton methods;
  - ensured safe cleanup (`offClick` + `hide`) without runtime crashes.

## 1.21.18 - 2026-02-25

### Changed
- Tournament details: removed extra top spacing by zeroing `PageHeader` paddings for this screen.
- `PageHeader` no longer renders empty title node when `title=""`.

## 1.21.17 - 2026-02-25

### Changed
- Tournament details: primary action is now driven by native Telegram `MainButton` instead of in-app sticky button.
- MainButton params (`text`, `color`, `text_color`, `is_active`) are configured dynamically per action state.
- For positive primary actions, MainButton uses brand accent color (`#14B875` in light, `#8EEFA4` in dark).

### Fixed
- Added proper MainButton lifecycle cleanup on page exit/unmount: `offClick` + `hide`.

## 1.21.16 - 2026-02-25

### Changed
- Reverted Telegram `MainButton` integration on tournament details screen.
- Restored in-app sticky primary action button for tournament actions (join/start/open/leave/complete).

### Fixed
- Removed duplicate mutation trigger risks in tournament details action handlers.

## 1.21.15 - 2026-02-25

### Fixed
- Added fail-safe handling for Telegram `MainButton` in tournament details:
  - all `MainButton` calls are wrapped in `try/catch`;
  - if Telegram client throws once, MainButton integration is disabled for that screen session.
- Prevents blank details screen on Telegram clients with unstable/incompatible MainButton behavior.

## 1.21.14 - 2026-02-25

### Fixed
- Tournament details no longer crash to a blank screen when Telegram `MainButton` API is partially unavailable.
- Added defensive guards for `MainButton` methods before calling `show/hide/setParams/onClick/offClick`.

## 1.21.13 - 2026-02-25

### Changed
- Tournament details header layout updated:
  - status moved below tournament title;
  - actions menu (`...`) moved to the right of title/status block.
- Tournament title now safely wraps up to 2 lines without overlapping status/menu controls.
- Removed star rating display from participants list on tournament details screen.

## 1.21.12 - 2026-02-25

### Changed
- Profile: restored fill background for stats block and set it to the same color as page background (`bg-tg-bg`).

## 1.21.11 - 2026-02-25

### Changed
- Tournament details: removed custom sticky CTA button.
- Primary tournament action now uses native Telegram `MainButton` (`show/hide`, `setParams`, `onClick/offClick`).

## 1.21.10 - 2026-02-25

### Changed
- Profile: renamed stats label from `Матчи` to `Турниры`.
- Profile: stats labels (`Уровень`, `Турниры`) are aligned to the same hint color used in menu items.
- Profile: removed fill background from the stats block (kept only accent outline).

## 1.21.9 - 2026-02-25

### Changed
- Replaced in-app back arrows with native Telegram BackButton API (`show/hide + onClick/offClick`) via `PageHeader`.
- Removed remaining arrow glyph in admin fallback navigation label.

## 1.21.8 - 2026-02-25

### Changed
- Accent-filled elements now use a forced dark text color token (`--tg-btn-text: --brand-dark`), including dark theme.
- Removed remaining `text-white` on accent badge in profile and switched to `text-tg-btn-text`.

## 1.21.7 - 2026-02-25

### Changed
- Profile stats block now uses Telegram secondary background and brand accent border treatment.
- Profile colors updated:
  - level value uses brand primary accent;
  - matches value uses Telegram text color;
  - labels, username and menu icons use Telegram hint color.
- All profile gray separators/borders switched to `rgba(142, 142, 147, 0.3)`.

## 1.21.6 - 2026-02-25

### Changed
- Added global brand accent tokens: `--brand-accent-primary`, `--brand-accent-secondary`, `--brand-dark`.
- Added dark theme override for brand accents via `prefers-color-scheme: dark` and `.dark` class support.
- Mapped app accent variables (`--tg-accent`, `--tg-accent2`, `--tg-btn`) to brand tokens so accent updates apply across all screens.

## 1.21.5 - 2026-02-25

### Changed
- Tournament details screen redesigned:
  - sharper meta header (title + status badge + compact subtitle + location);
  - replaced stat tiles with participant progress bar (`participants/max` + courts count);
  - `Share` moved to secondary button under progress.
- Added tournament actions menu (top-right): copy tournament code and cancel tournament.
- Main tournament action moved to sticky bottom CTA (join/start/open/leave/complete by context).
- Tabs styling updated: inactive muted labels, active tab with thicker accent underline.

## 1.21.4 - 2026-02-25

### Changed
- Frontend design tokens switched to Telegram UI Colors for all base surfaces/text/borders.
- Tailwind `tg.*` palette now resolves from CSS variables (`var(--tg-...)`) instead of hardcoded base hex colors.
- Kept hardcoded only brand accent tokens and accent gradient.

## 1.21.3 - 2026-02-25

### Changed
- Tournaments list: reordered tabs so `Все` is the last tab.
- Tournament details: stats block aligned and rebuilt to match profile stats style, with same gradient border and vertical separators.

## 1.21.2 - 2026-02-25

### Changed
- Profile:
  - restored stats separators with the same style as menu separators (`white/15`);
  - "Wins" stat is hidden when wins count is `0`;
  - stats columns stay equal-width based on visible items count;
  - organizer badge near name now uses accent background with a simple white check icon.

## 1.21.1 - 2026-02-25

### Changed
- Tournament details:
  - stats values switched to white in stats block;
  - copy icon moved to the label line after `Код`;
  - removed extra border/highlight styling from code block in stats.
- Tournaments list:
  - added `Запланированные` tab (shows tournaments with `draft` status).

## 1.21.0 - 2026-02-25

### Changed
- Profile: stats card highlighted as main block, values increased to `24px` bold, labels aligned with menu text color, separators removed.
- Profile: menu block background softened to blend with app background.
- Tournaments list: simplified cards (only format as tag, date/courts as plain text with monochrome icons, location as secondary text line).
- Tournaments list: top filter switched to segmented-control style.
- Tournament details: share button becomes accent-filled in active status and hidden for cancelled status.
- Tournament details: stats card restyled to match profile stats style.
- Tournament details: tournament code is now clickable and copies value to clipboard with copy icon.
- Tournament status labels remain text-only (no status icons).

## 1.20.8 - 2026-02-25

### Fixed
- Fully restored `.github/workflows/ci.yml` and `.github/workflows/deploy-frontend-vercel.yml` from commit `a3256ab63107517d6eae298af20ffbf2baefa4b0`.

## 1.20.7 - 2026-02-25

### Fixed
- Restored `pnpm` usage in CI and frontend deploy workflows.
- Added explicit `pnpm` installation (`npm i -g pnpm@8.15.8`) so `vercel build` can run without `spawn pnpm ENOENT`.
- Added explicit npm/pnpm registry setup and retries for `pnpm install` to reduce `ERR_PNPM_FETCH_403` risk.

## 1.20.6 - 2026-02-25

### Fixed
- Frontend Vercel deploy workflow no longer uses `pnpm` for install/build.
- Switched deploy job to `npm install` and `npm run build` to avoid `ERR_PNPM_FETCH_403` during dependency installation.

## 1.20.5 - 2026-02-25

### Fixed
- Restored both `.github/workflows/ci.yml` and `.github/workflows/deploy-frontend-vercel.yml` exactly to commit `a3256ab` (last known state where frontend deploy was successful).

## 1.20.4 - 2026-02-25

### Fixed
- Added robust Vercel token handling in deploy workflow: `VERCEL_TOKEN || VERSEL_TOKEN`.
- Added explicit secret validation step for `VERCEL_TOKEN/VERSEL_TOKEN`, `VERCEL_ORG_ID`, and `VERCEL_PROJECT_ID` to fail with clear diagnostics.

## 1.20.3 - 2026-02-25

### Fixed
- Restored CI/deploy workflow configs to the last known working baseline from commit `c8e9675`.
- Frontend CI and Vercel deploy now use the exact same `setup-node + npm install` flow that previously passed.

## 1.20.2 - 2026-02-25

### Fixed
- Switched frontend GitHub workflows from `pnpm` to `npm` to remove dependency on `pnpm` binary in runners.
- CI and frontend deploy now run `npm install` + `npm run ...`, eliminating `Unable to locate executable file: pnpm` failures.

## 1.20.1 - 2026-02-25

### Fixed
- Fixed GitHub Actions failure in `actions/setup-node@v4` (`Unable to locate executable file: pnpm`).
- Removed `cache: pnpm` from `setup-node` steps in CI and frontend deploy workflows, because `pnpm` is installed in the next step.

## 1.20.0 - 2026-02-25

### Changed
- Unified app icons to a single free library: `lucide-react`.
- Replaced emoji/custom icon mix with minimal monochrome vector icons across frontend screens.
- Updated bottom navigation, profile menu/icons, tournaments, bookings, booking flow, and success/score screens to one icon style.
- Removed emoji-based icon labels from shared UI/status labels and Telegram share text.

## 1.19.3 - 2026-02-25

### Fixed
- Frontend CI/deploy now installs `pnpm` via `npm install -g pnpm@9.12.3`.
- This bypasses `pnpm/action-setup` and `corepack` bootstrap instability on GitHub runners while keeping pnpm-based install/build.

## 1.19.2 - 2026-02-25

### Fixed
- Frontend CI/deploy switched back to `pnpm` with `corepack` (without `pnpm/action-setup` self-installer).
- Added explicit public npm registry config in workflow (`https://registry.npmjs.org/`) to avoid auth-related `403` on `pnpm` bootstrap.
- Enabled pnpm cache in GitHub Actions for frontend jobs.

## 1.19.1 - 2026-02-25

### Fixed
- GitHub Actions frontend jobs no longer depend on `pnpm/action-setup`.
- CI and Vercel deploy workflows switched to `npm install` + `npm run ...`, fixing pipeline failures caused by `pnpm` installer fetch `403`.

## 1.19.0 - 2026-02-25

### Changed
- Bottom navigation switched to unified monochrome SVG icon set.
- Active tab now uses filled accent icon + accent text; inactive tabs stay muted outline.
- Bottom nav got translucent background, clear top border, and blur effect.
- Bottom nav icon/text proportions aligned to 24px icon and 11px medium text.
- Profile stats separators restored and matched to menu divider style (`1px`, `white/15`).

## 1.18.0 - 2026-02-25

### Changed
- Profile stats block redesigned to 3 columns: `Level`, `Matches`, `Wins`.
- Removed win rate and rating from profile stats.
- Moved organizer verification indicator near user name (green check).
- Removed separate organizer status block from profile.
- Menu icons switched to unified monochrome style.
- `Help` renamed to `Support`; `About app` icon changed to info icon.

## 1.17.0 - 2026-02-25

### Changed
- Added format-specific leaderboard scoring and ranking rules for all tournament formats.
- Americano leaderboard points are normalized by `points_per_match`.
- Mexicano and King of Court now rank by raw scored points from submitted match scores.

### Added
- Documentation of scoring and ranking rules: `docs/tournament_scoring.md`.

## 1.16.0 - 2026-02-25

### Changed
- Added confirmation dialog before leaving a tournament from the registration screen.

## 1.15.0 - 2026-02-25

### Changed
- In tournament participants list, only organizer/admin can see `Replace` action.
- Removed inline `Delete` action from participant cards.
- Replaced `You are registered` status with explicit `Leave tournament` action button.

## 1.14.0 - 2026-02-25

### Added
- Player level model (`D-` to `C+`) in backend user profile and API.
- Profile UI level selector with immediate update (`PATCH /users/me`).
- Participant level badge on tournament details screen.

## 1.13.0 - 2026-02-24

### Changed
- Organizer is no longer auto-added to tournament participants on create/open.
- Organizer can now explicitly join their own tournament during registration.
- Added leave endpoint so organizer can leave participant list without losing organizer rights.

## 1.12.0 - 2026-02-24

### Changed
- Tournament format selector on create screen is now a compact dropdown instead of a card list.
- Selected format description is shown below the dropdown.

## 1.11.0 - 2026-02-24

### Added
- New tournament formats: `americano`, `mexicano`, `king_of_court`, `doubles_matches`.
- Format-specific settings model (`format_settings`) in tournament API and DB.
- Per-format settings UI on tournament creation screen.

### Changed
- Tournament cards/detail now show human-readable labels for all new formats.
- Match generation now uses format settings (round count and timing) for non-bracket formats.

## 1.10.0 - 2026-02-24

### Changed
- Hidden tournament creation buttons for users without organizer/admin permissions.
- Updated profile organizer status label for regular users to "Игрок".

## 1.9.0 - 2026-02-24

### Changed
- Match score submission is now organizer/admin-only.
- Match result is applied immediately as `completed` (no participant confirmation step).
- Tournament notifications updated for organizer-submitted results.

## 1.8.0 - 2026-02-24

### Added
- Organizer approval model: users now have `organizer_approved`.
- Admin API to grant access by Telegram ID (`organizer` / `admin` role).
- New in-app admin screen to grant organizer/admin rights by Telegram ID.

### Changed
- Tournament creation is now restricted to approved organizers (or admins).
- User role default changed to `user` for new accounts.
- Profile now displays organizer status (`approved`, `pending`, or non-organizer).

## 1.7.0 - 2026-02-24

### Added
- New "About app" screen with version and user-facing changelog.
- Product backlog file (`BACKLOG.md`) for roadmap tracking.

### Changed
- Home screen refocused on tournaments (quick actions + upcoming tournaments list).
- Hidden "Courts" section from bottom navigation.
- Hidden "Bookings" section from bottom navigation and profile menu.
- Version label now stays in sync with latest changelog entry.

## 1.6.0 - 2026-02-24

### Added
- Tournament moderation endpoints: kick participant and replace participant.
- Moderator controls in tournament participant list (`Remove`, `Replace`).
- Participant replacement by `@username` or internal `user_id`.

## 1.5.0 - 2026-02-24

### Added
- RBAC foundation with user roles: `user`, `organizer`, `admin`, `superadmin`.
- Role-aware access checks for tournament management operations.
- Admin bootstrap via `ADMIN_TELEGRAM_IDS`.

### Changed
- `/users/me` now includes `role`.

## 1.4.0 - 2026-02-24

### Fixed
- Correct participant count in organizer join notifications.
- Active tournaments now appear in the "Open" tournaments list.

### Added
- Automatic tournament completion when all playable matches are completed.

## 1.3.0 - 2026-02-24

### Added
- In-app notification center and notification API.
- Telegram deep-link sharing to specific tournament mini app context.
- Startup splash loader for mini app opening flow.

### Improved
- Participant avatars sourced from Telegram photos in tournament views.
