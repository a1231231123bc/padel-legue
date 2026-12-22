"""Handler for "Буду" / "Не смогу" under the attendance request.

The same buttons are sent in a DM and under the group list of unconfirmed
players, so the message itself is edited only in a private chat.
"""

import logging

import httpx
from aiogram import Router
from aiogram.types import CallbackQuery

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="attendance_callback")

_GENERIC_ERROR = "Не удалось сохранить ответ. Попробуйте позже."


@router.callback_query(lambda c: c.data and c.data.startswith("attend:"))
async def handle_attendance_callback(callback: CallbackQuery) -> None:
    _, _, rest = (callback.data or "").partition(":")
    answer, _, code = rest.partition(":")
    if answer not in ("yes", "no") or not code or not callback.from_user:
        await callback.answer("Неверная ссылка", show_alert=True)
        return
    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot process attendance callback")
        await callback.answer("Сервис временно недоступен", show_alert=True)
        return

    coming = answer == "yes"
    path = "confirm-attendance" if coming else "leave-from-callback"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/{path}",
                json={"telegram_id": callback.from_user.id, "tournament_code": code},
                headers={"X-Bot-Secret": bot_settings.bot_secret},
            )
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await callback.answer("Ошибка связи. Попробуйте позже.", show_alert=True)
        return

    if resp.status_code == 200:
        text = "✅ Участие подтверждено. До встречи на корте!" if coming else "❌ Вы отменили запись."
        await callback.answer(text)
        await _close_private_request(callback, text)
    elif not coming and resp.status_code in (400, 404):
        # Not in the roster, or the tournament has already started.
        await callback.answer("Вы не записаны или турнир уже начался", show_alert=True)
    elif resp.status_code == 400:
        await callback.answer(str(resp.json().get("detail", _GENERIC_ERROR))[:190], show_alert=True)
    elif resp.status_code == 404:
        await callback.answer("Турнир не найден", show_alert=True)
    else:
        logger.warning("Attendance API error: %s %s", resp.status_code, resp.text)
        await callback.answer(_GENERIC_ERROR, show_alert=True)


async def _close_private_request(callback: CallbackQuery, text: str) -> None:
    message = callback.message
    if message is None or message.chat.type != "private":
        return
    try:
        await message.edit_text(f"{message.html_text}\n\n{text}", reply_markup=None)
    except Exception:  # message too old or already edited
        logger.info("Could not edit attendance request in chat %s", message.chat.id)
