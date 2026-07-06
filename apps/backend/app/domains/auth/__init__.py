"""Auth domain — own JWT sessions + pluggable identity providers.

The pivot moves identity off Telegram: a global ``User`` can have several
``AuthIdentity`` rows (telegram / apple / google / vk / dev), and the backend
issues its **own** JWT (access + refresh). League context is NOT in the token
— it is passed per-request via ``X-League-Id`` (see [[padel-league-pivot]]).

Groundwork state (2026-07): JWT + identity table + device tokens + a provider
interface are all in place. Real OAuth providers (apple/google/vk) are stubbed
— wiring one later means implementing a single ``verify()`` method. The ``dev``
provider works now so the app already runs on real JWT sessions.
"""
