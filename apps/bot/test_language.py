"""After /start and after a language is picked, the bot says how to get into the app."""

import asyncio
import os
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("BOT_TOKEN", "1:test")
from aiogram.types import CallbackQuery, Chat, Message, User  # noqa: E402
from handlers import language  # noqa: E402

APP = "https://bloom.example.com"
USER = User(id=1, is_bot=False, first_name="Ann", language_code="ru")


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(language.bot_settings, "webapp_url", APP)
    monkeypatch.setattr(language.bot_settings, "bot_secret", "s")


def _message(chat_type: str) -> Message:
    return Message(message_id=1, date=datetime.now(), chat=Chat(id=1, type=chat_type), from_user=USER)


def _pick(monkeypatch, lang: str, chat_type: str = "private"):
    edit = AsyncMock()
    monkeypatch.setattr(Message, "edit_text", edit)
    monkeypatch.setattr(CallbackQuery, "answer", AsyncMock())
    monkeypatch.setattr(
        language.httpx.AsyncClient, "post", AsyncMock(return_value=SimpleNamespace(status_code=200))
    )
    tap = CallbackQuery(
        id="1", from_user=USER, chat_instance="1", data=f"setlang:{lang}", message=_message(chat_type)
    )
    asyncio.run(language.on_pick(tap))
    edit.assert_awaited_once()
    return edit.await_args.args[0], edit.await_args.kwargs["reply_markup"].inline_keyboard


@pytest.mark.parametrize(
    ("lang", "hint", "button"),
    [("ru", "нажмите «Открыть»", "Открыть"), ("en", "tap “Open”", "Open")],
)
def test_picked_language_shows_the_way_into_the_app(monkeypatch, lang, hint, button):
    text, rows = _pick(monkeypatch, lang)
    assert hint in text
    assert rows[0][0].text == button
    assert rows[0][0].web_app.url == APP
    assert [b.callback_data for b in rows[1]] == ["setlang:ru", "setlang:en"]


def test_no_app_button_in_a_group(monkeypatch):
    """Telegram refuses the whole message if it has such a button there."""
    text, rows = _pick(monkeypatch, "ru", "supergroup")
    assert "Открыть" not in text
    assert len(rows) == 1


def test_start_shows_the_way_into_the_app(monkeypatch):
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    asyncio.run(language.cmd_start(_message("private")))
    assert "нажмите «Открыть»" in answer.await_args.args[0]
    assert answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0].web_app.url == APP
