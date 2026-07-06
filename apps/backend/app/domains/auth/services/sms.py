"""SMS delivery — pluggable providers.

``console`` (default) just logs the message; the whole phone-login flow works
end-to-end in dev without a paid gateway. A real aggregator (SMSC, Twilio, …)
is added by implementing ``AsyncSmsProvider.send`` and registering it in
``get_sms_provider``; nothing else in the OTP flow changes.
"""

from __future__ import annotations

import logging
from typing import Protocol

from app.config import settings

logger = logging.getLogger(__name__)


class SmsProvider(Protocol):
    name: str

    async def send(self, phone: str, text: str) -> None:
        """Deliver ``text`` to ``phone`` (E.164). Raise on hard failure."""
        ...


class ConsoleSmsProvider:
    """Dev provider: logs the SMS instead of sending it."""

    name = "console"

    async def send(self, phone: str, text: str) -> None:
        logger.info("[SMS:console] to=%s text=%s", phone, text)


class _UnconfiguredSmsProvider:
    """Placeholder for a named-but-unwired prod provider."""

    def __init__(self, name: str) -> None:
        self.name = name

    async def send(self, phone: str, text: str) -> None:
        raise RuntimeError(
            f"SMS provider '{self.name}' is selected but not implemented. "
            f"Implement its send() in app/domains/auth/services/sms.py."
        )


def get_sms_provider() -> SmsProvider:
    name = (settings.sms_provider or "console").strip().lower()
    if name == "console":
        return ConsoleSmsProvider()
    # Real aggregators plug in here, e.g.:
    #   if name == "smsc": return SmscProvider()
    return _UnconfiguredSmsProvider(name)
