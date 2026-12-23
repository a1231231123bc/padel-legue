"""Pavel's hard rule (23 Dec 2026): both «Наличными на месте» and «Я оплатил(а)»
under the bot's messages must reach the backend."""

import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("BOT_TOKEN", "1:test")
from handlers import receipts  # noqa: E402


@pytest.mark.parametrize("action", ["cash", "paid"])
def test_button_reaches_the_backend(monkeypatch, action):
    call = AsyncMock(return_value=SimpleNamespace(status_code=200, json=lambda: {"text": "ok"}))
    monkeypatch.setattr(receipts, "_call", call)
    user = SimpleNamespace(id=1, language_code="ru")
    tap = SimpleNamespace(
        data=f"rcpt:{action}:ABCD1234", from_user=user, answer=AsyncMock(),
        message=SimpleNamespace(answer=AsyncMock()),
    )
    asyncio.run(receipts.receipt_button(tap))
    call.assert_awaited_once_with(f"/{action}", user, {"tournament_code": "ABCD1234"})
    tap.message.answer.assert_awaited_once()
