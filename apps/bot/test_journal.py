"""What the bot writes to the journal, and what it must not."""

import asyncio
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("BOT_TOKEN", "1:test")
import journal  # noqa: E402
from aiogram.exceptions import TelegramForbiddenError  # noqa: E402
from aiogram.methods import AnswerCallbackQuery, GetMe, SendMessage  # noqa: E402
from aiogram.types import Update  # noqa: E402

ANNA = {"id": 7, "is_bot": False, "first_name": "Анна", "username": "anna"}


def _update(text=None, chat="private", data=None):
    message = {"message_id": 1, "date": 1, "chat": {"id": 7, "type": chat}, "text": text or "x"}
    if data is None:
        return Update.model_validate({"update_id": 1, "message": {**message, "from": ANNA}})
    message["reply_markup"] = {"inline_keyboard": [[{"text": "Наличными на месте", "callback_data": data}]]}
    return Update.model_validate({"update_id": 1, "callback_query": {
        "id": "1", "from": ANNA, "chat_instance": "1", "data": data, "message": message,
    }})


@pytest.fixture
def events(monkeypatch):
    found = []
    monkeypatch.setattr(journal, "put", found.append)
    return found


def test_button_is_written_with_its_name():
    row = journal.incoming(_update(data="rcpt:cash:ABCD1234"))
    assert (row["action"], row["label"], row["text"]) == ("button", "Наличными на месте", "rcpt:cash:ABCD1234")
    assert (row["telegram_id"], row["name"], row["username"]) == (7, "Анна", "anna")


def test_login_secrets_are_not_written():
    assert journal.incoming(_update("/start login_SECRET"))["text"] == "/start login"
    assert "SECRET" not in str(journal.incoming(_update(data="weblogin:42:SECRET")))


def test_talk_of_the_group_is_not_written():
    assert journal.incoming(_update("всем привет", chat="supergroup")) is None
    assert journal.incoming(_update("/link", chat="supergroup"))["text"] == "/link"


def test_crash_of_a_handler_is_written_and_not_hidden(events):
    async def broken(_event, _data):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        asyncio.run(journal.IncomingJournal()(broken, _update("/start"), {}))
    assert [e.get("error") for e in events] == [None, "RuntimeError"]


def test_answers_and_failures_are_written(events):
    async def ok(_bot, _method):
        return SimpleNamespace(ok=True)

    async def blocked(_bot, method):
        raise TelegramForbiddenError(method=method, message="bot was blocked by the user")

    async def run():
        out = journal.OutgoingJournal()
        await out(ok, None, GetMe())
        await out(ok, None, AnswerCallbackQuery(callback_query_id="1"))
        await out(ok, None, SendMessage(chat_id=7, text="Вы записаны"))
        with pytest.raises(TelegramForbiddenError):
            await out(blocked, None, SendMessage(chat_id=7, text="Привет"))

    asyncio.run(run())
    assert [(e["action"], e["text"], "error" in e) for e in events] == [
        ("send", "Вы записаны", False), ("send", "Привет", True),
    ]
