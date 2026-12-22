"""Reliable notifications API — produces outbox rows.

Use this when you change DB state and need to send a Telegram message
afterwards. The outbox worker handles delivery with retries; you don't have
to await Telegram inline.

    from app.services.notifications import enqueue_telegram_message

    await enqueue_telegram_message(
        db,
        chat_id=user.telegram_id,
        text="Турнир начался!",
        button_text="Открыть",
        button_url="https://t.me/...",
    )

The legacy ``send_telegram_message`` in ``telegram_notifications`` continues
to work for code that genuinely needs to know the resulting ``message_id``
(e.g. to edit the message later). New code SHOULD prefer this enqueue API.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.outbox import enqueue


async def enqueue_telegram_message(
    db: AsyncSession,
    *,
    chat_id: int,
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
    button_web_app_url: str | None = None,
    button_callback_data: str | None = None,
    message_thread_id: int | None = None,
    parse_mode: str | None = None,
    reply_markup: dict | None = None,
    scheduled_for: datetime | None = None,
) -> int:
    """Enqueue a Telegram sendMessage. Returns outbox row id."""
    payload: dict[str, Any] = {"chat_id": int(chat_id), "text": text}
    if button_text is not None:
        payload["button_text"] = button_text
    if button_url is not None:
        payload["button_url"] = button_url
    if button_web_app_url is not None:
        payload["button_web_app_url"] = button_web_app_url
    if button_callback_data is not None:
        payload["button_callback_data"] = button_callback_data
    if message_thread_id is not None:
        payload["message_thread_id"] = int(message_thread_id)
    if parse_mode is not None:
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup

    row = await enqueue(
        db,
        kind="telegram.sendMessage",
        payload=payload,
        scheduled_for=scheduled_for,
    )
    return row.id


async def enqueue_telegram_edit(
    db: AsyncSession,
    *,
    chat_id: int,
    message_id: int,
    text: str,
    parse_mode: str | None = None,
    reply_markup: dict | None = None,
) -> int:
    """Enqueue a Telegram editMessageText. Returns outbox row id."""
    payload: dict[str, Any] = {
        "chat_id": int(chat_id),
        "message_id": int(message_id),
        "text": text,
    }
    if parse_mode is not None:
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup

    row = await enqueue(db, kind="telegram.editMessage", payload=payload)
    return row.id


async def enqueue_telegram_broadcast(
    db: AsyncSession,
    *,
    chat_ids: list[int] | set[int] | tuple[int, ...],
    text: str,
    button_text: str | None = None,
    button_url: str | None = None,
    parse_mode: str | None = None,
) -> list[int]:
    """Enqueue the same Telegram message to many chats.

    Each chat gets its own outbox row, so failures on one don't block the
    rest. Returns the list of outbox row ids.

    Use for fire-and-forget broadcasts (announcements, batch notifications).
    For a single message where the caller needs the ``message_id`` back,
    use the legacy ``send_telegram_message`` instead.
    """
    unique_ids = {int(c) for c in chat_ids if c}
    ids: list[int] = []
    for chat_id in unique_ids:
        row_id = await enqueue_telegram_message(
            db,
            chat_id=chat_id,
            text=text,
            button_text=button_text,
            button_url=button_url,
            parse_mode=parse_mode,
        )
        ids.append(row_id)
    return ids
