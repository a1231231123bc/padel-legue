"""Receipts of payments by the club's link: a photo or a PDF in the private chat.

The bot reads the text on the receipt, the backend checks it and tells the
admins. Their buttons under the receipt come back here.
"""

import hashlib
import logging

import httpx
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from config import bot_settings
from i18n import lang_header, lang_of, tr
from receipt_ocr import MAX_BYTES, read_text

logger = logging.getLogger(__name__)

router = Router(name="receipts")

_FAILED = "Не удалось обработать чек. Попробуйте позже."


async def _call(path: str, user, payload: dict) -> httpx.Response | None:
    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot handle receipts")
        return None
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            return await client.post(
                f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/receipts{path}",
                json={"telegram_id": user.id, **payload},
                headers={"X-Bot-Secret": bot_settings.bot_secret, **lang_header(user)},
            )
    except httpx.RequestError:
        logger.exception("Failed to call backend about a receipt")
        return None


def _error(resp: httpx.Response | None, lang: str) -> str:
    if resp is not None and resp.status_code in (404, 409):
        return str(resp.json().get("detail") or tr(_FAILED, lang))
    if resp is not None:
        logger.warning("Receipt API error: %s %s", resp.status_code, resp.text[:300])
    return tr(_FAILED, lang)


def _keyboard(answer: dict) -> InlineKeyboardMarkup | None:
    rows = [[InlineKeyboardButton(text=b["text"], callback_data=b["data"])] for b in answer["buttons"]]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


@router.message(
    CommandStart(deep_link=True),
    lambda m: m.chat.type == "private" and (m.text or "").partition(" ")[2] == "receipt",
)
async def ask_for_receipt(message: Message, command: CommandObject) -> None:
    """«Отправить чек» in the app."""
    await message.answer(
        tr("Пришлите сюда фото, скриншот или PDF чека. На нём должны быть видны сумма, валюта и дата.",
           lang_of(message.from_user))
    )


@router.message(F.chat.type == "private", F.photo | F.document)
async def receive_receipt(message: Message, bot: Bot) -> None:
    user = message.from_user
    if user is None:
        return
    lang = lang_of(user)
    if message.photo:
        file, kind = message.photo[-1], "photo"
    else:
        file, kind = message.document, "document"
        mime = file.mime_type or ""
        if not (mime.startswith("image/") or mime == "application/pdf"):
            await message.reply(tr("Нужен чек: фото, скриншот или PDF.", lang))
            return
    if (file.file_size or 0) > MAX_BYTES:
        await message.reply(tr("Файл больше 10 МБ. Пришлите скриншот чека.", lang))
        return
    try:
        await bot.send_chat_action(message.chat.id, "typing")
        downloaded = await bot.download(file)
        data = downloaded.read() if downloaded else b""
    except TelegramAPIError:
        logger.exception("Could not download a receipt")
        data = b""
    if not data:
        await message.reply(tr(_FAILED, lang))
        return
    resp = await _call("", user, {
        "file_id": file.file_id,
        "file_kind": kind,
        "sha256": hashlib.sha256(data).hexdigest(),
        "text": await read_text(data),
    })
    if resp is None or resp.status_code != 200:
        await message.reply(_error(resp, lang), parse_mode=None)
        return
    answer = resp.json()
    await message.reply(answer["text"], reply_markup=_keyboard(answer), parse_mode=None)


@router.callback_query(F.data.startswith("rcpt:"))
async def receipt_button(callback: CallbackQuery) -> None:
    _, action, *ids = (callback.data or "").split(":")
    user, lang = callback.from_user, lang_of(callback.from_user)
    if action in ("paid", "cash"):
        resp = await _call(f"/{action}", user, {"tournament_code": ":".join(ids)})
        if resp is None or resp.status_code != 200:
            await callback.answer(_error(resp, lang)[:200], show_alert=True)
            return
        await callback.answer()
        if callback.message:
            await callback.message.answer(resp.json()["text"], parse_mode=None)
        return
    numbers = [int(i) for i in ids if i.isdigit()]
    if len(numbers) != (2 if action == "game" else 1):
        await callback.answer(tr("Ошибка", lang))
        return
    if action == "game":
        resp = await _call("/game", user, {"receipt_id": numbers[0], "tournament_id": numbers[1]})
    else:
        resp = await _call("/decide", user, {"receipt_id": numbers[0], "action": action})
    if resp is None or resp.status_code != 200:
        await callback.answer(_error(resp, lang)[:200], show_alert=True)
        return
    await callback.answer()
    message, text = callback.message, resp.json()["text"]
    if not isinstance(message, Message):
        return
    try:
        if action == "game":
            await message.edit_text(text, reply_markup=None, parse_mode=None)
        elif message.text:  # «Я оплатил» came without a picture
            await message.edit_text(f"{message.text}\n\n{text}", reply_markup=None, parse_mode=None)
        else:  # under the picture, instead of the buttons
            await message.edit_caption(
                caption=f"{message.caption or ''}\n\n{text}"[:1024], reply_markup=None, parse_mode=None
            )
    except TelegramAPIError as exc:  # too old
        logger.info("Receipt message not edited: %s", exc)
