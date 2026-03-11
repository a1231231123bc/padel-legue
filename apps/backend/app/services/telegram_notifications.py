import logging
from collections.abc import Iterable
from datetime import datetime
from urllib.parse import quote

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

WEEKDAY_RU = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")
MONTH_GEN_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)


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


def _web_app_url(entry_code: str) -> str:
    """Build Mini App URL with start param. Using web_app (not t.me url) ensures initData is passed for payments."""
    base = settings.webapp_url.rstrip("/")
    start_param = quote(f"tournament_{entry_code}")
    return f"{base}/?startapp={start_param}"


async def send_telegram_message(
    *,
    chat_id: int,
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
    button_web_app_url: str | None = None,
    message_thread_id: int | None = None,
    parse_mode: str | None = None,
) -> None:
    api_url = f"https://api.telegram.org/bot{settings.bot_token}/sendMessage"
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if message_thread_id is not None:
        payload["message_thread_id"] = message_thread_id
    if button_text and (button_web_app_url or button_url):
        # Prefer web_app: opens Mini App directly with full initData (required for payments)
        if button_web_app_url:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": button_text, "web_app": {"url": button_web_app_url}}]],
            }
        else:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": button_text, "url": button_url}]],
            }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(api_url, json=payload)
            response.raise_for_status()
    except Exception:
        logger.exception("Failed to send Telegram message to chat_id=%s", chat_id)


def format_community_announcement(
    tournament,
    participants_count: int = 0,
    venue_maps_url: str | None = None,
    participant_names: list[str] | None = None,
) -> str:
    """Format tournament announcement for community chat."""
    try:
        dt = datetime.strptime(tournament.date, "%Y-%m-%d")
        day_name = WEEKDAY_RU[dt.weekday()]
        month_gen = MONTH_GEN_RU[dt.month - 1] if 1 <= dt.month <= 12 else ""
        date_display = f"{dt.day} {month_gen}"
    except (ValueError, IndexError):
        day_name = ""
        date_display = tournament.date

    time_str = (tournament.start_time or "")[:5]
    when_line = f"{day_name}, {date_display} в {time_str}" if (day_name and time_str) else f"{date_display} в {time_str}" if time_str else date_display

    max_p = tournament.max_participants or (tournament.courts_count or 1) * 4
    venue = tournament.venue_name or "Место уточняется"
    venue_maps_url = venue_maps_url or (
        tournament.format_settings or {}
    ).get("venue_maps_url")
    venue_display = (
        f'<a href="{venue_maps_url}">{venue}</a>' if venue_maps_url else venue
    )

    levels = f"{tournament.min_level or '—'} / {tournament.max_level or '—'}"

    price = "Бесплатно"
    if tournament.format_settings:
        p = tournament.format_settings.get("participation_price_aed") or tournament.format_settings.get("participation_price")
        if isinstance(p, (int, float)) and p > 0:
            price = f"{int(p)} AED"

    filled = min(participants_count, max_p)
    bar_len = min(max_p, 12)
    bar_filled = int(round(filled / max_p * bar_len)) if max_p else 0
    progress_bar = "■" * bar_filled + "□" * (bar_len - bar_filled)

    names = participant_names or []

    lines = [
        "🎾 Открыта запись на игру!",
        "",
        f"🗓 Когда: {when_line}",
        f"📍 Локация: {venue_display}",
        f"💰 Взнос: {price}",
        f"📈 Уровень: {levels}",
        "",
        f"[{progress_bar}] {participants_count}/{max_p}",
        "",
    ]

    if names:
        lines.append("👥 Участники:")
        for i, name in enumerate(names, 1):
            lines.append(f"{i}. 🎾 {name}")
        lines.append("")
    else:
        lines.append("👥 Участники:")
        lines.append("Будь первым! 🏆")
        lines.append("")

    desc = (tournament.description or "").strip()
    if desc:
        lines.append(desc.replace("<", "&lt;").replace(">", "&gt;"))
        lines.append("")

    lines.append("👇 Чтобы занять место, нажмите кнопку «Записаться»")

    return "\n".join(lines)


async def send_community_announcement(
    *,
    chat_id: int,
    tournament,
    deep_link: str,
    message_thread_id: int | None = None,
    participants_count: int = 0,
    venue_maps_url: str | None = None,
    participant_names: list[str] | None = None,
) -> None:
    """Send tournament announcement to community chat with join button."""
    text = format_community_announcement(
        tournament,
        participants_count=participants_count,
        venue_maps_url=venue_maps_url,
        participant_names=participant_names,
    )
    # Use web_app when configured: opens Mini App directly with initData (payments work from chat button)
    web_app_url = _web_app_url(tournament.entry_code) if settings.webapp_url else None
    await send_telegram_message(
        chat_id=chat_id,
        text=text,
        button_text="Записаться",
        button_url=None if web_app_url else deep_link,
        button_web_app_url=web_app_url,
        message_thread_id=message_thread_id,
        parse_mode="HTML",
    )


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
