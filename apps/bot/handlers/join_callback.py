"""Handler for "Записаться" callback from community announcement."""

import logging

import httpx
from aiogram import Router
from aiogram.types import CallbackQuery

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="join_callback")


@router.callback_query(lambda c: c.data and c.data.startswith("join:"))
async def handle_join_callback(callback: CallbackQuery) -> None:
    """User tapped "Записаться" in community announcement. Call backend to add participant."""
    if not callback.data or not callback.from_user or not callback.message:
        await callback.answer("Ошибка", show_alert=True)
        return

    tournament_code = callback.data[5:].strip()  # "join:ABC" -> "ABC"
    if not tournament_code:
        await callback.answer("Неверная ссылка", show_alert=True)
        return

    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot process join callback")
        await callback.answer("Сервис временно недоступен", show_alert=True)
        return

    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/join-from-callback"
    payload = {
        "telegram_id": callback.from_user.id,
        "first_name": callback.from_user.first_name or "Участник",
        "last_name": callback.from_user.last_name,
        "username": callback.from_user.username,
        "tournament_code": tournament_code,
        "chat_id": callback.message.chat.id,
        "message_id": callback.message.message_id,
    }
    headers = {"X-Bot-Secret": bot_settings.bot_secret, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                await callback.answer("✅ Вы записаны! Вам пришло уведомление в ЛС.")
            elif resp.status_code == 400:
                err = resp.json().get("detail", "Ошибка")
                if "Already registered" in str(err):
                    await callback.answer("Вы уже в списке!")
                else:
                    await callback.answer(err[:100], show_alert=True)
            elif resp.status_code == 404:
                await callback.answer("Турнир не найден", show_alert=True)
            else:
                logger.warning("Join-from-callback API error: %s %s", resp.status_code, resp.text)
                await callback.answer("Не удалось записаться. Попробуйте позже.", show_alert=True)
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await callback.answer("Ошибка связи. Попробуйте позже.", show_alert=True)
