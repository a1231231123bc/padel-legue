"""Sentry error reporting — opt-in via SENTRY_DSN.

If ``SENTRY_DSN`` is unset, ``init_sentry()`` is a no-op. We don't import
sentry_sdk at module top-level so adding the dependency to a deployment
that doesn't use Sentry is free.
"""

from __future__ import annotations

import logging

from app.config import settings

logger = logging.getLogger(__name__)


def init_sentry() -> None:
    dsn = (settings.sentry_dsn or "").strip()
    if not dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.asyncio import AsyncioIntegration
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration
    except ImportError:
        logger.warning(
            "SENTRY_DSN is set but sentry-sdk is not installed; skipping init"
        )
        return

    sentry_sdk.init(
        dsn=dsn,
        environment=settings.environment,
        release=None,  # set via SENTRY_RELEASE env var or deployment tooling
        traces_sample_rate=settings.sentry_traces_sample_rate,
        profiles_sample_rate=settings.sentry_profiles_sample_rate,
        send_default_pii=False,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            StarletteIntegration(transaction_style="endpoint"),
            SqlalchemyIntegration(),
            AsyncioIntegration(),
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
    )
    logger.info("Sentry initialised (env=%s)", settings.environment)
