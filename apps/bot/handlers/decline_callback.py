"""Handler for "Отказаться" callback from pay-or-decline DM."""

import logging

import httpx
from aiogram import Router
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

from config import bot_settings
from i18n import lang_header, lang_of, tr

logger = logging.getLogger(__name__)

router = Router(name="decline_callback")


@router.callback_query(lambda c: c.data and c.data.startswith("decline:"))
async def handle_decline_callback(callback: CallbackQuery) -> None:
    """User tapped "Отказаться" in DM — remove from tournament."""
    if not callback.data or not callback.from_user or not callback.message:
        await callback.answer(tr("Ошибка", lang_of(callback.from_user)), show_alert=True)
        return
    lang = lang_of(callback.from_user)

    tournament_code = callback.data[8:].strip()  # "decline:ABC" -> "ABC"
    if not tournament_code:
        await callback.answer(tr("Неверная ссылка", lang), show_alert=True)
        return

    if not bot_settings.bot_secret:
        logger.warning("BOT_SECRET not set, cannot process decline callback")
        await callback.answer(tr("Сервис временно недоступен", lang), show_alert=True)
        return

    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/leave-from-callback"
    payload = {
        "telegram_id": callback.from_user.id,
        "tournament_code": tournament_code,
    }
    headers = {
        "X-Bot-Secret": bot_settings.bot_secret,
        "Content-Type": "application/json",
        **lang_header(callback.from_user),
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                lang = lang_of(callback.from_user, resp)
                await callback.answer(tr("Вы вышли из турнира.", lang))
                try:
                    await callback.message.edit_text(
                        tr("❌ Вы отказались от участия в турнире.", lang),
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[]),
                    )
                except Exception:
                    pass
            elif resp.status_code == 400:
                err = resp.json().get("detail", tr("Ошибка", lang))
                await callback.answer(err[:100], show_alert=True)
            elif resp.status_code == 404:
                await callback.answer(tr("Турнир не найден", lang), show_alert=True)
            else:
                logger.warning("Leave-from-callback API error: %s %s", resp.status_code, resp.text)
                await callback.answer(tr("Не удалось выйти. Попробуйте позже.", lang), show_alert=True)
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await callback.answer(tr("Ошибка связи. Попробуйте позже.", lang), show_alert=True)
