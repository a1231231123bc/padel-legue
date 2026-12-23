"""The bot's side of the journal: what people press and write, what the bot answers.

Events go to the backend in the background, so nobody waits for them, and a
failure to write one never gets in the way of an answer. Only what is addressed
to the bot is written: buttons, commands, private messages. The talk of the
group is nobody's business here.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from typing import Any

import httpx
from aiogram import BaseMiddleware, Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramAPIError
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageCaption,
    EditMessageText,
    SendMessage,
    TelegramMethod,
)
from aiogram.types import CallbackQuery, Message, TelegramObject, Update
from config import bot_settings

logger = logging.getLogger(__name__)

MAX_TEXT = 1000
_RETRIES = (2, 10, 60)  # seconds; long enough for the backend to restart
_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)
# Whose tap is being handled: a pop-up answer does not say whom it is for.
_person: ContextVar[int | None] = ContextVar("journal_person", default=None)


def put(event: dict[str, Any]) -> None:
    try:
        # The time of the event: it may wait here while the backend restarts.
        _queue.put_nowait({**event, "at": time.time()})
    except asyncio.QueueFull:
        logger.warning("Journal queue is full, an event is lost")


async def _send(events: list[dict[str, Any]]) -> None:
    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/journal"
    for delay in (*_RETRIES, None):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    url, json={"events": events}, headers={"X-Bot-Secret": bot_settings.bot_secret}
                )
            if resp.status_code < 500:
                if resp.status_code != 200:
                    logger.warning("Journal refused: HTTP %s", resp.status_code)
                return
        except httpx.RequestError as exc:
            logger.info("Journal is not reachable: %s", type(exc).__name__)
        if delay:
            await asyncio.sleep(delay)
    logger.warning("Journal: %d event(s) lost", len(events))


async def worker() -> None:
    while True:
        events = [await _queue.get()]
        while len(events) < 50 and not _queue.empty():
            events.append(_queue.get_nowait())
        try:
            await _send(events)
        except Exception:
            logger.exception("Journal worker failed")


def _without_secret(text: str) -> str:
    """The link and the buttons of the site login carry a one-time token."""
    for prefix in ("/start login_", "weblogin:"):
        if text.startswith(prefix):
            return prefix.rstrip("_:")
    return text


def _pressed(callback: CallbackQuery) -> str | None:
    # Telegram does not show the buttons of a message that is too old.
    markup = callback.message.reply_markup if isinstance(callback.message, Message) else None
    for row in markup.inline_keyboard if markup else ():
        for button in row:
            if button.callback_data == callback.data:
                return button.text
    return None


def _message(message: Message) -> dict[str, Any] | None:
    text = message.text or message.caption or ""
    if message.chat.type != "private" and not text.startswith("/"):
        return None
    if message.photo or message.document:
        return {"action": "file", "text": text[:MAX_TEXT]}
    return {"action": "message", "text": _without_secret(text)[:MAX_TEXT] or message.content_type}


def incoming(update: Update) -> dict[str, Any] | None:
    """What a person did, or None when it is not addressed to the bot."""
    if callback := update.callback_query:
        user, chat = callback.from_user, callback.message.chat if callback.message else None
        event: dict[str, Any] | None = {
            "action": "button", "text": _without_secret(callback.data or ""),
            "label": _pressed(callback),
        }
    elif message := update.message:
        user, chat, event = message.from_user, message.chat, _message(message)
    elif member := update.my_chat_member:
        # In a private chat: started the bot, or blocked it.
        user, chat = member.from_user, member.chat
        event = {"action": "member", "text": str(member.new_chat_member.status)}
    else:
        return None
    if event is None or user is None:
        return None
    return {
        **event, "direction": "in", "telegram_id": user.id, "chat_id": chat.id if chat else None,
        "name": user.full_name, "username": user.username,
    }


class IncomingJournal(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        row = incoming(event) if isinstance(event, Update) else None
        if row is None:
            return await handler(event, data)
        _person.set(row["telegram_id"])
        put(row)  # before the answer: that is the order of things
        try:
            return await handler(event, data)
        except Exception as exc:
            put({**row, "error": type(exc).__name__})
            raise


def outgoing(method: TelegramMethod[Any]) -> dict[str, Any] | None:
    if isinstance(method, AnswerCallbackQuery):
        return {"action": "answer", "text": method.text, "telegram_id": _person.get()}
    if isinstance(method, SendMessage):
        action, text = "send", method.text
    elif isinstance(method, EditMessageText):
        action, text = "edit", method.text
    elif isinstance(method, EditMessageCaption):
        action, text = "edit", method.caption
    else:
        return None
    chat_id = method.chat_id if isinstance(method.chat_id, int) else None
    return {"action": action, "text": (text or "")[:MAX_TEXT], "chat_id": chat_id, "telegram_id": chat_id}


class OutgoingJournal(BaseRequestMiddleware):
    async def __call__(self, make_request: Any, bot: Bot, method: TelegramMethod[Any]) -> Any:
        row = outgoing(method)
        try:
            result = await make_request(bot, method)
        except TelegramAPIError as exc:
            if row:
                put({**row, "direction": "out", "error": str(exc)[:300]})
            raise
        if row and (row["action"] != "answer" or row["text"]):
            put({**row, "direction": "out"})
        return result
