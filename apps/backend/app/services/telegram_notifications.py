import logging
from collections.abc import Iterable
from urllib.parse import quote

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


def tournament_deep_link(entry_code: str) -> str:
    bot_username = settings.telegram_bot_username.lstrip("@").strip()
    app_short_name = settings.telegram_app_short_name.strip()
    start_param = quote(f"tournament_{entry_code}")
    if app_short_name:
        return f"https://t.me/{bot_username}/{app_short_name}?startapp={start_param}"
    return f"https://t.me/{bot_username}?startapp={start_param}"


def tournament_confirm_invite_deep_link(entry_code: str) -> str:
    """Deep link for waitlist invite — opens confirm-invite screen directly."""
    bot_username = settings.telegram_bot_username.lstrip("@").strip()
    app_short_name = settings.telegram_app_short_name.strip()
    start_param = quote(f"tournament_confirminvite_{entry_code}")
    if app_short_name:
        return f"https://t.me/{bot_username}/{app_short_name}?startapp={start_param}"
    return f"https://t.me/{bot_username}?startapp={start_param}"


async def send_telegram_message(
    *,
    chat_id: int,
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
) -> None:
    api_url = f"https://api.telegram.org/bot{settings.bot_token}/sendMessage"
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if button_text and button_url:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": button_text, "url": button_url}]],
        }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(api_url, json=payload)
            response.raise_for_status()
    except Exception:
        logger.exception("Failed to send Telegram message to chat_id=%s", chat_id)


async def broadcast_telegram_message(
    *,
    chat_ids: Iterable[int],
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
) -> None:
    unique_ids = {chat_id for chat_id in chat_ids if chat_id}
    for chat_id in unique_ids:
        await send_telegram_message(
            chat_id=chat_id,
            text=text,
            button_text=button_text,
            button_url=button_url,
        )
