import logging
from collections.abc import Iterable
from datetime import datetime
from urllib.parse import quote

import httpx

from app.config import settings
from app.i18n import resolve_lang, tr

logger = logging.getLogger(__name__)

WEEKDAY_RU = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")
MONTH_GEN_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
WEEKDAY_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTH_EN = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def human_date(date_str: str, lang: str | None = None, *, weekday: bool = True) -> str:
    """'2026-12-24' → 'Четверг, 24 декабря' / 'Thursday, 24 December'."""
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except (TypeError, ValueError):
        return date_str or ""
    if resolve_lang(lang) == "en":
        day = f"{dt.day} {MONTH_EN[dt.month - 1]}"
        return f"{WEEKDAY_EN[dt.weekday()]}, {day}" if weekday else day
    day = f"{dt.day} {MONTH_GEN_RU[dt.month - 1]}"
    return f"{WEEKDAY_RU[dt.weekday()]}, {day}" if weekday else day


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


def community_announcement_reply_markup(entry_code: str, lang: str | None = None) -> dict:
    """Inline keyboard for community announcement (used when editing message)."""
    callback_data = f"join:{entry_code}"[:64]
    return {"inline_keyboard": [[{"text": tr("Записаться", lang), "callback_data": callback_data}]]}


def card_payments_enabled() -> bool:
    """Online card payments work only when a Ziina key is configured.

    Without it (e.g. the Bloom instance, cash only) messages must not ask the
    player to pay in the app or show an «Оплатить» button that would fail.
    """
    return bool(settings.ziina_api_key.strip())


def pay_instruction(lang: str | None = None) -> str:
    if card_payments_enabled():
        return tr("Оплатите в приложении, чтобы занять место.", lang)
    return tr("Место за вами, оплата наличными на месте.", lang)


def _web_app_url(entry_code: str, pay: bool = False) -> str:
    """Build Mini App URL with start param. Using web_app (not t.me url) ensures initData is passed for payments."""
    base = settings.webapp_url.rstrip("/")
    prefix = "tournament_pay_" if pay else "tournament_"
    start_param = quote(f"{prefix}{entry_code}")
    return f"{base}/?startapp={start_param}"


def tournament_pay_deep_link(entry_code: str) -> str:
    """t.me deep link for pay flow — falls back when webapp_url is not set."""
    bot_username = settings.telegram_bot_username.lstrip("@").strip()
    app_short_name = settings.telegram_app_short_name.strip()
    start_param = quote(f"tournament_pay_{entry_code}")
    if app_short_name:
        return f"https://t.me/{bot_username}/{app_short_name}?startapp={start_param}"
    return f"https://t.me/{bot_username}?startapp={start_param}"


def tournament_pay_link(entry_code: str) -> str:
    """Best URL for pay flow: web_app when configured (initData), else t.me."""
    if settings.webapp_url and settings.webapp_url.strip():
        return _web_app_url(entry_code, pay=True)
    return tournament_pay_deep_link(entry_code)


async def send_telegram_message(
    *,
    chat_id: int,
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
    button_web_app_url: str | None = None,
    button_callback_data: str | None = None,
    message_thread_id: int | None = None,
    parse_mode: str | None = None,
) -> int | None:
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
    if button_text and (button_callback_data or button_web_app_url or button_url):
        if button_callback_data:
            # Callback: bot receives callback_query, adds participant, edits message
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": button_text, "callback_data": button_callback_data}]],
            }
        elif button_web_app_url:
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
            data = response.json()
            if data.get("ok") and "result" in data:
                return int(data["result"].get("message_id"))
    except Exception:
        logger.exception("Failed to send Telegram message to chat_id=%s", chat_id)
    return None


async def edit_telegram_message(
    *,
    chat_id: int,
    message_id: int,
    text: str,
    parse_mode: str | None = None,
    reply_markup: dict | None = None,
) -> None:
    api_url = f"https://api.telegram.org/bot{settings.bot_token}/editMessageText"
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(api_url, json=payload)
            response.raise_for_status()
    except Exception:
        logger.exception("Failed to edit Telegram message chat_id=%s msg_id=%s", chat_id, message_id)


def format_community_announcement(
    tournament,
    participants_count: int = 0,
    venue_maps_url: str | None = None,
    participant_names: list[str] | None = None,
    waitlist_names: list[str] | None = None,
    lang: str | None = None,
) -> str:
    """Format tournament announcement for community chat."""
    time_str = (tournament.start_time or "")[:5]
    day = human_date(tournament.date, lang)
    when_line = tr("{day} в {time}", lang, day=day, time=time_str) if time_str else day

    max_p = tournament.max_participants or (tournament.courts_count or 1) * 4
    venue = tournament.venue_name or tr("Место уточняется", lang)
    venue_maps_url = venue_maps_url or (
        tournament.format_settings or {}
    ).get("venue_maps_url")
    venue_display = (
        f'<a href="{venue_maps_url}">{venue}</a>' if venue_maps_url else venue
    )

    levels = f"{tournament.min_level or '—'} / {tournament.max_level or '—'}"

    price = tr("Бесплатно", lang)
    if tournament.format_settings:
        p = tournament.format_settings.get("participation_price_aed") or tournament.format_settings.get("participation_price")
        if isinstance(p, int | float) and p > 0:
            price = f"{int(p)} AED"

    filled = min(participants_count, max_p)
    bar_len = min(max_p, 12)
    bar_filled = int(round(filled / max_p * bar_len)) if max_p else 0
    progress_bar = "■" * bar_filled + "□" * (bar_len - bar_filled)

    names = participant_names or []

    lines = [
        "<b>" + tr("🎾 Открыта запись на игру!", lang) + "</b>",
        "",
        f"<b>🗓 {when_line}</b>",
        f"<b>📍 {venue_display}</b>",
        f"<b>💰 {price}</b>",
        f"<b>📈 {levels}</b>",
        "",
        f"<b>[{progress_bar}] {participants_count}/{max_p}</b>",
        "",
        "<b>" + tr("👥 Участники:", lang) + "</b>",
    ]

    if names:
        for i, name in enumerate(names, 1):
            lines.append(f"{i}. 🎾 {name}")
        lines.append("")
    else:
        lines.append(tr("Будь первым! 🏆", lang))
        lines.append("")

    waitlist = waitlist_names or []
    if waitlist:
        lines.append("<b>📋 Waiting list:</b>")
        for i, name in enumerate(waitlist, 1):
            lines.append(f"{i}. 🎾 {name}")
        lines.append("")

    desc = (tournament.description or "").strip()
    if desc:
        lines.append(desc.replace("<", "&lt;").replace(">", "&gt;"))
        lines.append("")

    bot_mention = f"@{settings.telegram_bot_username.lstrip('@')}"
    lines.append("<b>" + tr("‼️ Обязательно запусти бот {bot} для получения уведомлений, оплаты, редактирования профиля (имя, уровень) и управления записями.", lang, bot=bot_mention) + "</b>")
    lines.append("")
    lines.append("<b>" + tr("👇 Чтобы занять место, нажмите кнопку «Записаться»", lang) + "</b>")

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
    waitlist_names: list[str] | None = None,
    lang: str | None = None,
) -> int | None:
    """Send tournament announcement with callback button. Bot handles tap → add participant → edit message.
    Returns message_id if successful, so caller can store it for later edits."""
    text = format_community_announcement(
        tournament,
        participants_count=participants_count,
        venue_maps_url=venue_maps_url,
        participant_names=participant_names,
        waitlist_names=waitlist_names,
        lang=lang,
    )
    # callback_data: bot adds participant inline, edits message, sends DM for payment
    callback_data = f"join:{tournament.entry_code}"[:64]
    return await send_telegram_message(
        chat_id=chat_id,
        text=text,
        button_text=tr("Записаться", lang),
        button_callback_data=callback_data,
        message_thread_id=message_thread_id,
        parse_mode="HTML",
    )


async def refresh_community_announcement_for_tournament(db, tournament_id: int) -> None:
    """Load tournament, fetch participant data, and edit community announcement if message_id is stored.
    Call after any participant list change (manual add, kick, replace, leave)."""
    from app.repositories.court import CourtRepository
    from app.repositories.tournament import TournamentRepository

    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        return
    org = getattr(tournament, "organizer", None)
    chat_id = getattr(org, "community_chat_id", None) if org else None
    msg_id = getattr(tournament, "community_announcement_message_id", None)
    if not chat_id or not msg_id:
        return
    participants_count = await repo.count_participants(tournament.id)
    participant_names = await repo.get_confirmed_participant_names(tournament.id)
    waitlist_names = await repo.get_waitlisted_participant_names(tournament.id)
    court = await CourtRepository(db).get_by_name(tournament.venue_name or "")
    venue_maps_url = court.maps_url if court else None
    await refresh_community_announcement(
        chat_id=chat_id,
        message_id=msg_id,
        tournament=tournament,
        participants_count=participants_count,
        participant_names=participant_names,
        venue_maps_url=venue_maps_url,
        waitlist_names=waitlist_names,
        lang=getattr(org, "language", None),
    )


async def refresh_community_announcement(
    *,
    chat_id: int,
    message_id: int,
    tournament,
    participants_count: int,
    participant_names: list[str],
    venue_maps_url: str | None = None,
    waitlist_names: list[str] | None = None,
    lang: str | None = None,
) -> None:
    """Edit existing community announcement with updated participant list."""
    new_text = format_community_announcement(
        tournament,
        participants_count=participants_count,
        venue_maps_url=venue_maps_url,
        participant_names=participant_names,
        waitlist_names=waitlist_names or [],
        lang=lang,
    )
    reply_markup = community_announcement_reply_markup(tournament.entry_code, lang)
    await edit_telegram_message(
        chat_id=chat_id,
        message_id=message_id,
        text=new_text,
        parse_mode="HTML",
        reply_markup=reply_markup,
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


def format_pay_or_decline_dm(
    *,
    tournament_title: str,
    date: str,
    start_time: str,
    price_aed: int | float,
    venue_name: str | None = None,
    venue_maps_url: str | None = None,
    lang: str | None = None,
) -> str:
    """User-friendly message when participant joined via callback and needs to pay."""
    time_str = (start_time or "")[:5]
    lines = [
        tr("🎾 Вы записались на турнир «{title}»!", lang, title=tournament_title),
        "",
        "📅 " + tr("{day} в {time}", lang, day=date, time=time_str),
    ]
    if venue_name and venue_name.strip():
        venue_escaped = venue_name.strip().replace("<", "&lt;").replace(">", "&gt;")
        if venue_maps_url and venue_maps_url.strip():
            lines.append(f'📍 <a href="{venue_maps_url.strip()}">{venue_escaped}</a>')
        else:
            lines.append(f"📍 {venue_escaped}")
    lines.extend([
        tr("💰 Участие: {price} AED", lang, price=int(price_aed)),
        "",
        pay_instruction(lang),
        tr("Если передумали — нажмите «Отказаться».", lang),
    ])
    return "\n".join(lines)


def _pay_or_decline_reply_markup(entry_code: str, lang: str | None = None) -> dict:
    """Two buttons: Отказаться (callback) and Оплатить (web_app preferred for initData, else url).

    Cash-only instances get «Открыть турнир» instead of «Оплатить».
    """
    has_webapp = bool(settings.webapp_url and settings.webapp_url.strip())
    if not card_payments_enabled():
        open_btn = (
            {"text": tr("Открыть турнир", lang), "web_app": {"url": _web_app_url(entry_code)}}
            if has_webapp
            else {"text": tr("Открыть турнир", lang), "url": tournament_deep_link(entry_code)}
        )
        return {
            "inline_keyboard": [
                [{"text": tr("Отказаться", lang), "callback_data": f"decline:{entry_code}"[:64]}, open_btn],
            ],
        }
    if has_webapp:
        pay_url = _web_app_url(entry_code, pay=True)
        pay_btn = {"text": tr("Оплатить", lang), "web_app": {"url": pay_url}}
    else:
        pay_btn = {"text": tr("Оплатить", lang), "url": tournament_pay_deep_link(entry_code)}
    return {
        "inline_keyboard": [
            [
                {"text": tr("Отказаться", lang), "callback_data": f"decline:{entry_code}"[:64]},
                pay_btn,
            ],
        ],
    }


async def send_pay_or_decline_message(
    *,
    chat_id: int,
    text: str,
    entry_code: str,
    lang: str | None = None,
) -> int | None:
    """Send message with two buttons: Отказаться and Оплатить. Returns message_id if successful."""
    api_url = f"https://api.telegram.org/bot{settings.bot_token}/sendMessage"
    payload: dict[str, object] = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
        "parse_mode": "HTML",
        "reply_markup": _pay_or_decline_reply_markup(entry_code, lang),
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.post(api_url, json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("ok") and "result" in data:
                return int(data["result"].get("message_id"))
    except Exception:
        logger.exception("Failed to send pay-or-decline message to chat_id=%s", chat_id)
    return None


def format_paid_dm(
    *,
    tournament_title: str,
    date: str,
    start_time: str,
    venue_name: str | None = None,
    venue_maps_url: str | None = None,
    lang: str | None = None,
) -> str:
    """Message when participant has paid — show confirmation and Посмотреть детали button."""
    time_str = (start_time or "")[:5]
    lines = [
        tr("✅ Оплачено! Вы в турнире «{title}»", lang, title=tournament_title),
        "",
        "📅 " + tr("{day} в {time}", lang, day=date, time=time_str),
    ]
    if venue_name and venue_name.strip():
        venue_escaped = venue_name.strip().replace("<", "&lt;").replace(">", "&gt;")
        if venue_maps_url and venue_maps_url.strip():
            lines.append(f'📍 <a href="{venue_maps_url.strip()}">{venue_escaped}</a>')
        else:
            lines.append(f"📍 {venue_escaped}")
    return "\n".join(lines)


def _paid_dm_reply_markup(entry_code: str, lang: str | None = None) -> dict:
    """Single button: Посмотреть детали (opens tournament)."""
    url = tournament_deep_link(entry_code)
    return {
        "inline_keyboard": [[{"text": tr("Посмотреть детали", lang), "url": url}]],
    }


async def edit_pay_dm_to_paid(
    *,
    chat_id: int,
    message_id: int,
    tournament_title: str,
    date: str,
    start_time: str,
    venue_name: str | None = None,
    venue_maps_url: str | None = None,
    entry_code: str,
    lang: str | None = None,
) -> None:
    """Edit the pay-or-decline DM to show paid state with Посмотреть детали button."""
    text = format_paid_dm(
        tournament_title=tournament_title,
        date=date,
        start_time=start_time,
        venue_name=venue_name,
        venue_maps_url=venue_maps_url,
        lang=lang,
    )
    await edit_telegram_message(
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        parse_mode="HTML",
        reply_markup=_paid_dm_reply_markup(entry_code, lang),
    )


async def send_paid_dm(
    *,
    chat_id: int,
    tournament_title: str,
    date: str,
    start_time: str,
    venue_name: str | None = None,
    venue_maps_url: str | None = None,
    entry_code: str,
    lang: str | None = None,
) -> int | None:
    """Send new DM with paid state (fallback when no message to edit). Returns message_id."""
    text = format_paid_dm(
        tournament_title=tournament_title,
        date=date,
        start_time=start_time,
        venue_name=venue_name,
        venue_maps_url=venue_maps_url,
        lang=lang,
    )
    return await send_telegram_message(
        chat_id=chat_id,
        text=text,
        button_text=tr("Посмотреть детали", lang),
        button_url=tournament_deep_link(entry_code),
        parse_mode="HTML",
    )
