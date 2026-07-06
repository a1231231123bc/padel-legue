"""Handler for /start — entry point when user opens the bot directly.

Behaviour:
  * Plain /start            → greeting + inline WebApp button "Открыть PadelBook".
  * /start <deep_link_arg>  → if the payload matches our deep-link prefixes
    (``tournament_<code>`` / ``tournament_pay_<code>`` /
    ``tournament_confirminvite_<code>``), forward it to the WebApp via
    ``?startapp=<payload>`` so the SPA opens the right screen / payment.
    The same payload also works when sharing ``t.me/<bot>?start=...``
    links outside Telegram.

We deliberately do **not** register the user against the backend here:
the WebApp itself creates the user record on the first ``GET /me``.
"""

from __future__ import annotations

import logging
from urllib.parse import quote

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="start")


_KNOWN_PREFIXES = (
    "tournament_pay_",
    "tournament_confirminvite_",
    "tournament_",
)


def _webapp_url(start_param: str | None) -> str:
    """Build the Mini App URL, optionally with a ``?startapp=`` payload."""
    base = bot_settings.webapp_url.rstrip("/") or "https://padelbook.ae"
    if not start_param:
        return f"{base}/"
    return f"{base}/?startapp={quote(start_param)}"


def _open_app_keyboard(start_param: str | None = None) -> InlineKeyboardMarkup:
    """Inline keyboard with a single ``web_app`` button that opens the SPA."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎾 Открыть PadelBook",
                    web_app=WebAppInfo(url=_webapp_url(start_param)),
                ),
            ],
        ],
    )


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    """Greet the user and offer to open the Mini App."""
    if message.chat.type != "private":
        # In groups /start is usually used to (re)introduce the bot. Don't spam.
        await message.reply(
            "Привет! Я бот PadelBook. Откройте меня в личных сообщениях, "
            "чтобы начать пользоваться приложением.",
        )
        return

    raw_payload = (command.args or "").strip()
    payload: str | None = None
    if raw_payload and any(raw_payload.startswith(p) for p in _KNOWN_PREFIXES):
        payload = raw_payload

    first_name = (message.from_user.first_name if message.from_user else None) or "игрок"

    if payload and payload.startswith("tournament_pay_"):
        text = (
            f"Привет, {first_name}!\n\n"
            "💳 Откройте приложение, чтобы оплатить участие в турнире."
        )
    elif payload and payload.startswith("tournament_confirminvite_"):
        text = (
            f"Привет, {first_name}!\n\n"
            "📨 Вас пригласили в турнир. Откройте приложение, чтобы подтвердить участие."
        )
    elif payload and payload.startswith("tournament_"):
        text = (
            f"Привет, {first_name}!\n\n"
            "🏆 Откройте приложение, чтобы посмотреть детали турнира и записаться."
        )
    else:
        text = (
            f"Привет, {first_name}! Добро пожаловать в <b>PadelBook</b> 🎾\n\n"
            "Бронируйте корты, играйте турниры и следите за рейтингом — всё внутри приложения.\n\n"
            "Нажмите кнопку ниже, чтобы открыть."
        )

    await message.answer(text, reply_markup=_open_app_keyboard(payload))
