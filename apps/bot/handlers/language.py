"""/language (and a plain /start): the player picks RU or EN for the bot.

The choice is saved on the backend in users.language, the same setting as the
switch in the app, so the bot, notifications and the app all follow it.
"""

import logging

import httpx
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

from config import bot_settings
from i18n import lang_of, tr

logger = logging.getLogger(__name__)

router = Router(name="language")

_PREFIX = "setlang:"


def _can_open(message: Message) -> bool:
    """Telegram allows a button that opens the app only in a private chat."""
    url = bot_settings.webapp_url
    return message.chat.type == "private" and url.startswith("https://") and "your-app" not in url


def _open_hint(lang: str) -> str:
    return "\n\n" + tr("👇 Чтобы записаться на игру, нажмите «Открыть».", lang)


def _keyboard(current: str | None, open_lang: str | None = None) -> InlineKeyboardMarkup:
    """RU/EN buttons; with open_lang, a button that opens the app goes above them."""

    def label(code: str, text: str) -> str:
        return f"✓ {text}" if code == current else text

    rows = [[
        InlineKeyboardButton(text=label("ru", "🇷🇺 Русский"), callback_data=f"{_PREFIX}ru"),
        InlineKeyboardButton(text=label("en", "🇬🇧 English"), callback_data=f"{_PREFIX}en"),
    ]]
    if open_lang:
        rows.insert(0, [InlineKeyboardButton(
            text=tr("Открыть", open_lang), web_app=WebAppInfo(url=bot_settings.webapp_url)
        )])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(Command("language", "lang"))
async def cmd_language(message: Message) -> None:
    await message.answer("Выберите язык / Choose your language", reply_markup=_keyboard(None))


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(message: Message) -> None:
    """Plain /start (deep links for login are handled earlier)."""
    lang = lang_of(message.from_user)
    can_open = _can_open(message)
    await message.answer(
        tr("Здесь будут приходить записи на игры и напоминания.", lang)
        + (_open_hint(lang) if can_open else "")
        + "\n\n"
        + "Выберите язык / Choose your language",
        reply_markup=_keyboard(None, lang if can_open else None),
    )


@router.callback_query(F.data.startswith(_PREFIX))
async def on_pick(callback: CallbackQuery) -> None:
    lang = callback.data.removeprefix(_PREFIX)
    if lang not in ("ru", "en"):
        await callback.answer()
        return
    user = callback.from_user
    if not bot_settings.bot_secret:
        await callback.answer(tr("Сервис временно недоступен. Попробуйте позже.", lang), show_alert=True)
        return

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/set-language",
                json={
                    "telegram_id": user.id,
                    "first_name": user.first_name or "",
                    "last_name": user.last_name,
                    "username": user.username,
                    "language": lang,
                },
                headers={"X-Bot-Secret": bot_settings.bot_secret, "X-Lang": lang},
            )
    except httpx.HTTPError as exc:
        logger.warning("set-language failed: %s", exc)
        resp = None

    if resp is None or resp.status_code != 200:
        await callback.answer(tr("Ошибка связи с сервером. Попробуйте позже.", lang), show_alert=True)
        return

    await callback.answer(tr("Готово", lang))
    if isinstance(callback.message, Message):
        can_open = _can_open(callback.message)
        text = (
            tr("✅ Язык: русский. Бот, уведомления и приложение теперь на русском.", lang)
            if lang == "ru"
            else tr("✅ Язык: английский. Бот, уведомления и приложение теперь на английском.", lang)
        )
        try:
            await callback.message.edit_text(
                text + (_open_hint(lang) if can_open else ""),
                reply_markup=_keyboard(lang, lang if can_open else None),
            )
        except TelegramBadRequest as exc:  # message unchanged or too old
            logger.debug("language message not edited: %s", exc)
