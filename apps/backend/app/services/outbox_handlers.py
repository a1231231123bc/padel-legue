"""Outbox handlers — register all known dispatch kinds at import time.

Importing this module is enough to register handlers via the
``register_handler`` decorator. Handlers receive the ``payload`` dict as it
was enqueued; they should never reach into the DB session — this is a
side-effect layer.

Handlers MUST raise on transient failure so the outbox dispatcher records
the attempt and reschedules. They MUST be idempotent within their kind
(Telegram sends are not — but outbox retries hide that with backoff).
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings
from app.services.outbox import register_handler

logger = logging.getLogger(__name__)


class TelegramApiError(RuntimeError):
    """Raised when Telegram returns a non-OK response. Triggers outbox retry."""


async def _telegram_call(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Direct Telegram Bot API call that raises on failure (so outbox can retry)."""
    api_url = f"https://api.telegram.org/bot{settings.bot_token}/{method}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(api_url, json=payload)
    # Treat 4xx as terminal, 5xx as transient — but uniformly raise; outbox
    # backoff is the dampener. Future: distinguish by status_code if needed.
    if response.status_code >= 400:
        raise TelegramApiError(
            f"{method} → HTTP {response.status_code}: {response.text[:500]}"
        )
    data = response.json()
    if not data.get("ok"):
        raise TelegramApiError(
            f"{method} → ok=false: {data.get('description', '')[:500]}"
        )
    return data


def _build_send_payload(p: dict[str, Any]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "chat_id": int(p["chat_id"]),
        "text": str(p["text"]),
        "disable_web_page_preview": True,
    }
    if p.get("parse_mode"):
        body["parse_mode"] = p["parse_mode"]
    if p.get("message_thread_id") is not None:
        body["message_thread_id"] = int(p["message_thread_id"])

    btn_text = p.get("button_text")
    if p.get("reply_markup") is not None:
        body["reply_markup"] = p["reply_markup"]
    elif btn_text:
        if p.get("button_callback_data"):
            body["reply_markup"] = {
                "inline_keyboard": [[{"text": btn_text, "callback_data": p["button_callback_data"]}]],
            }
        elif p.get("button_web_app_url"):
            body["reply_markup"] = {
                "inline_keyboard": [[{"text": btn_text, "web_app": {"url": p["button_web_app_url"]}}]],
            }
        elif p.get("button_url"):
            body["reply_markup"] = {
                "inline_keyboard": [[{"text": btn_text, "url": p["button_url"]}]],
            }
    return body


@register_handler("telegram.sendMessage")
async def _telegram_send_message(payload: dict[str, Any]) -> None:
    await _telegram_call("sendMessage", _build_send_payload(payload))


@register_handler("telegram.sendFile")
async def _telegram_send_file(payload: dict[str, Any]) -> None:
    """A photo or a document the bot has already received, by its file_id."""
    kind = "document" if payload["file_kind"] == "document" else "photo"
    body = {key: payload[key] for key in ("caption", "parse_mode", "reply_markup") if payload.get(key)}
    body |= {
        "chat_id": int(payload["chat_id"]),
        kind: payload["file_id"],
        "disable_notification": bool(payload.get("silent")),
    }
    await _telegram_call("sendDocument" if kind == "document" else "sendPhoto", body)


@register_handler("telegram.editMessage")
async def _telegram_edit_message(payload: dict[str, Any]) -> None:
    body: dict[str, Any] = {
        "chat_id": int(payload["chat_id"]),
        "message_id": int(payload["message_id"]),
        "text": str(payload["text"]),
        "disable_web_page_preview": True,
    }
    if payload.get("parse_mode"):
        body["parse_mode"] = payload["parse_mode"]
    if payload.get("reply_markup") is not None:
        body["reply_markup"] = payload["reply_markup"]
    await _telegram_call("editMessageText", body)
