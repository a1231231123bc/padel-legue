"""Handler for "Отказаться" callback from pay-or-decline DM."""

import logging

import httpx
from aiogram import Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="decline_callback")


@router.callback_query(lambda c: c.data and c.data.startswith("decline:"))
async def handle_decline_callback(callback: CallbackQuery) -> None:
    """User tapped "Отказаться" in DM — remove from tournament."""
    if not callback.data or not callback.from_user or not callback.message:
        await callback.answer("Ошибка", show_alert=True)
        return

    tournament_code = callback.data[8:].strip()  # "decline:ABC" -> "ABC"
    if not tournament_code:
        await callback.answer("Неверная ссылка", show_alert=True)
        return

    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot process decline callback")
        await callback.answer("Сервис временно недоступен", show_alert=True)
        return

    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/leave-from-callback"
    payload = {
        "telegram_id": callback.from_user.id,
        "tournament_code": tournament_code,
    }
    headers = {"X-Bot-Secret": bot_settings.bot_secret, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                await callback.answer("Вы вышли из турнира.")
                try:
                    await callback.message.edit_text(
                        "❌ Вы отказались от участия в турнире.",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[]),
                    )
                except Exception:
                    pass
            elif resp.status_code == 400:
                err = resp.json().get("detail", "Ошибка")
                await callback.answer(err[:100], show_alert=True)
            elif resp.status_code == 404:
                await callback.answer("Турнир не найден", show_alert=True)
            else:
                logger.warning("Leave-from-callback API error: %s %s", resp.status_code, resp.text)
                await callback.answer("Не удалось выйти. Попробуйте позже.", show_alert=True)
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await callback.answer("Ошибка связи. Попробуйте позже.", show_alert=True)
