# Changelog

All notable changes to this project are documented in this file.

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
