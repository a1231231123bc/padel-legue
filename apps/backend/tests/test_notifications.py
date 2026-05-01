"""Notifications enqueue API → produces correct outbox rows."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.outbox import Outbox, OutboxStatus
from app.services.notifications import (
    enqueue_telegram_edit,
    enqueue_telegram_message,
)


@pytest.mark.asyncio
async def test_enqueue_message_creates_outbox_row(db):
    row_id = await enqueue_telegram_message(
        db,
        chat_id=12345,
        text="Hello",
        button_text="Open",
        button_url="https://example.com",
    )
    await db.commit()

    row = (await db.execute(select(Outbox).where(Outbox.id == row_id))).scalar_one()
    assert row.status == OutboxStatus.pending
    assert row.kind == "telegram.sendMessage"
    assert row.payload["chat_id"] == 12345
    assert row.payload["text"] == "Hello"
    assert row.payload["button_text"] == "Open"
    assert row.payload["button_url"] == "https://example.com"


@pytest.mark.asyncio
async def test_enqueue_message_omits_unset_optionals(db):
    await enqueue_telegram_message(db, chat_id=1, text="x")
    await db.commit()
    row = (await db.execute(select(Outbox))).scalar_one()
    # Only chat_id + text should be in the payload
    assert set(row.payload.keys()) == {"chat_id", "text"}


@pytest.mark.asyncio
async def test_enqueue_edit_creates_outbox_row(db):
    row_id = await enqueue_telegram_edit(
        db,
        chat_id=1,
        message_id=42,
        text="updated",
        reply_markup={"inline_keyboard": []},
    )
    await db.commit()
    row = (await db.execute(select(Outbox).where(Outbox.id == row_id))).scalar_one()
    assert row.kind == "telegram.editMessage"
    assert row.payload["message_id"] == 42
    assert row.payload["reply_markup"] == {"inline_keyboard": []}
