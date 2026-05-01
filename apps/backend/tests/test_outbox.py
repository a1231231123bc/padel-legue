"""Outbox dispatcher behavior."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.outbox import Outbox, OutboxStatus
from app.services import outbox as outbox_svc


@pytest.fixture(autouse=True)
def _isolate_handlers():
    """Snapshot/restore the global handlers map so tests don't leak state."""
    saved = dict(outbox_svc._HANDLERS)
    yield
    outbox_svc._HANDLERS.clear()
    outbox_svc._HANDLERS.update(saved)


@pytest.mark.asyncio
async def test_enqueue_creates_pending_row(db):
    row = await outbox_svc.enqueue(
        db, kind="test.kind", payload={"hello": "world"}
    )
    await db.commit()

    fetched = (await db.execute(select(Outbox).where(Outbox.id == row.id))).scalar_one()
    assert fetched.status == OutboxStatus.pending
    assert fetched.attempts == 0
    assert fetched.payload == {"hello": "world"}


@pytest.mark.asyncio
async def test_process_pending_dispatches_and_marks_sent(db):
    received: list[dict] = []

    @outbox_svc.register_handler("test.ok")
    async def _h(payload):
        received.append(payload)

    await outbox_svc.enqueue(db, kind="test.ok", payload={"x": 1})
    await db.commit()

    n = await outbox_svc.process_pending(db)
    await db.commit()

    assert n == 1
    assert received == [{"x": 1}]

    row = (await db.execute(select(Outbox))).scalar_one()
    assert row.status == OutboxStatus.sent
    assert row.sent_at is not None


@pytest.mark.asyncio
async def test_process_pending_retries_on_failure(db):
    calls = {"n": 0}

    @outbox_svc.register_handler("test.flap")
    async def _h(payload):
        calls["n"] += 1
        raise RuntimeError("boom")

    await outbox_svc.enqueue(db, kind="test.flap", payload={}, max_attempts=3)
    await db.commit()

    # First attempt fails → row stays pending with scheduled_for in the future
    n = await outbox_svc.process_pending(db)
    await db.commit()
    assert n == 0
    row = (await db.execute(select(Outbox))).scalar_one()
    assert row.status == OutboxStatus.pending
    assert row.attempts == 1
    assert row.scheduled_for > datetime.now(UTC)
    assert "boom" in (row.last_error or "")
    assert calls["n"] == 1

    # Force scheduled_for to past so we can drain again without sleeping
    row.scheduled_for = datetime(2020, 1, 1, tzinfo=UTC)
    await db.commit()
    await outbox_svc.process_pending(db)
    await db.commit()

    row.scheduled_for = datetime(2020, 1, 1, tzinfo=UTC)
    await db.commit()
    await outbox_svc.process_pending(db)
    await db.commit()

    row = (await db.execute(select(Outbox))).scalar_one()
    assert row.attempts == 3
    assert row.status == OutboxStatus.dead


@pytest.mark.asyncio
async def test_process_pending_skips_future_scheduled(db):
    @outbox_svc.register_handler("test.scheduled")
    async def _h(payload):
        raise AssertionError("should not run yet")

    future = datetime(2099, 1, 1, tzinfo=UTC)
    await outbox_svc.enqueue(
        db, kind="test.scheduled", payload={}, scheduled_for=future
    )
    await db.commit()

    n = await outbox_svc.process_pending(db)
    await db.commit()
    assert n == 0


@pytest.mark.asyncio
async def test_unknown_kind_records_error(db):
    await outbox_svc.enqueue(db, kind="test.no_handler", payload={}, max_attempts=2)
    await db.commit()

    await outbox_svc.process_pending(db)
    await db.commit()
    row = (await db.execute(select(Outbox))).scalar_one()
    assert row.attempts == 1
    assert row.status == OutboxStatus.pending
    assert "No handler" in (row.last_error or "")


@pytest.mark.asyncio
async def test_skip_locked_lets_two_workers_drain_disjoint_rows(session_factory):
    """FOR UPDATE SKIP LOCKED: two parallel workers, no overlap, no deadlock."""

    @outbox_svc.register_handler("test.parallel")
    async def _h(payload):
        await asyncio.sleep(0.05)

    async with session_factory() as s:
        for i in range(20):
            await outbox_svc.enqueue(s, kind="test.parallel", payload={"i": i})
        await s.commit()

    async def _worker():
        async with session_factory() as s:
            n = await outbox_svc.process_pending(s, batch_size=10)
            await s.commit()
            return n

    a, b = await asyncio.gather(_worker(), _worker())
    assert a + b == 20

    async with session_factory() as s:
        sent = (await s.execute(
            select(Outbox).where(Outbox.status == OutboxStatus.sent)
        )).scalars().all()
        assert len(sent) == 20
