"""Login to the accounting site: /start login_<token> → pick the number shown on the site."""

import logging

import httpx
from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from config import bot_settings
from i18n import lang_of, tr

logger = logging.getLogger(__name__)

router = Router(name="web_login")

_PREFIX = "login_"
_EXPIRED = "Ссылка для входа устарела. Откройте сайт и начните вход заново."
_UNAVAILABLE = "Сервис временно недоступен. Попробуйте позже."
_RESULT = {
    "approved": "✅ Вы вошли. Вернитесь в браузер, страница откроется сама.",
    "denied": "Вход отменён. Если это были вы, начните вход на сайте заново.",
    "forbidden": "Бухгалтерия доступна только администраторам.",
}


async def _call(path: str, payload: dict) -> httpx.Response | None:
    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot process web login")
        return None
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.post(
                f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/web-login/{path}",
                json=payload,
                headers={"X-Bot-Secret": bot_settings.bot_secret},
            )
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        return None


@router.message(
    CommandStart(deep_link=True),
    lambda m: m.chat.type == "private" and (m.text or "").partition(" ")[2].startswith(_PREFIX),
)
async def start_login(message: Message, command: CommandObject) -> None:
    token = (command.args or "").removeprefix(_PREFIX)
    resp = await _call("options", {"token": token})
    lang = lang_of(message.from_user)
    if resp is None or resp.status_code not in (200, 404):
        await message.answer(tr(_UNAVAILABLE, lang))
        return
    if resp.status_code == 404:
        await message.answer(tr(_EXPIRED, lang))
        return
    options = resp.json()["options"]
    await message.answer(
        tr(
            "Вход в бухгалтерию на сайте. Какое число сейчас у вас на экране?\n\n"
            "Если вы не открывали сайт, нажмите «Это не я».",
            lang,
        ),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text=code, callback_data=f"weblogin:{code}:{token}")
                    for code in options
                ],
                [InlineKeyboardButton(text=tr("Это не я", lang), callback_data=f"weblogin:no:{token}")],
            ]
        ),
    )


@router.callback_query(lambda c: c.data and c.data.startswith("weblogin:"))
async def answer_login(callback: CallbackQuery) -> None:
    _, code, token = (callback.data or "").split(":", 2)
    user = callback.from_user
    resp = await _call(
        "answer",
        {
            "token": token,
            "code": code,
            "telegram_id": user.id,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "username": user.username,
        },
    )
    lang = lang_of(user)
    if resp is not None and resp.status_code == 200:
        text = tr(_RESULT.get(resp.json().get("status", ""), _UNAVAILABLE), lang)
    elif resp is not None and resp.status_code == 404:
        text = tr(_EXPIRED, lang)
    else:
        await callback.answer(tr(_UNAVAILABLE, lang), show_alert=True)
        return
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(text, reply_markup=None)
