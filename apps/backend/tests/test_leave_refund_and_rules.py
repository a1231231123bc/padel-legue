"""Late leavers get no money back; admins write the club rules."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import WalletTransaction
from app.domains.payments.services.leave_refund import refund_deadline_hours
from app.domains.tournaments.timeutil import tournament_tz
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)

from .test_attendance_and_notices import client  # noqa: F401 — fixture


async def _paid_game(db, organizer, player, hours_left, *, status="confirmed", **format_settings):
    """A game that starts in ``hours_left`` hours, with one player who paid."""
    start = datetime.now(tournament_tz()) + timedelta(hours=hours_left)
    t = Tournament(
        title="Т", format=TournamentFormat.americano, status=TournamentStatus.registration,
        date=start.strftime("%Y-%m-%d"), start_time=start.strftime("%H:%M:%S"),
        organizer_id=organizer.id, venue_name="x", courts_count=1, min_level="D-", max_level="C+",
        max_participants=4, format_settings=format_settings,
    )
    db.add(t)
    await db.flush()
    db.add(TournamentParticipant(tournament_id=t.id, user_id=player.id, status=status))
    db.add(Payment(
        tournament_id=t.id, user_id=player.id, ziina_intent_id=f"i{t.id}", amount=12_000,
        status=PaymentStatus.completed,
    ))
    await db.commit()
    return t


async def _balance(session_factory, user) -> int:
    async with session_factory() as s:
        return await s.scalar(
            select(func.coalesce(func.sum(WalletTransaction.amount), 0))
            .where(WalletTransaction.user_id == user.id)
        )


@pytest.fixture
async def people(make_user):
    return await make_user(role="admin"), await make_user()


@pytest.mark.parametrize(("hours_left", "setting", "refunded"), [
    (9, 8, 12_000),
    (7, 8, 0),
    (13, None, 12_000),  # the club default, 12 h
    (11, None, 0),
    (1, 0, 12_000),
])
async def test_leaving_in_the_app(
    client, db, session_factory, people, monkeypatch, hours_left, setting, refunded,  # noqa: F811
):
    monkeypatch.setattr(settings, "refund_deadline_hours", 12)
    organizer, player = people
    game = {} if setting is None else {"refund_deadline_hours": setting}
    t = await _paid_game(db, organizer, player, hours_left, **game)
    client.user = player
    # Older app versions ask for the refund first; it must not pay twice.
    r = await client.post("/payments/tournament-refund", json={"tournament_id": t.id})
    assert r.json()["credited"] == refunded
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200
    assert await _balance(session_factory, player) == refunded


async def test_without_the_setting_refunds_until_the_start(client, db, session_factory, people):  # noqa: F811
    organizer, player = people
    t = await _paid_game(db, organizer, player, 1)
    client.user = player
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200
    assert await _balance(session_factory, player) == 12_000


@pytest.mark.parametrize("status", [ParticipantStatus.waitlisted.value, ParticipantStatus.invited.value])
async def test_waiting_player_always_refunded(client, db, session_factory, people, status):  # noqa: F811
    organizer, player = people
    t = await _paid_game(db, organizer, player, 1, status=status, refund_deadline_hours=12)
    client.user = player
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200
    assert await _balance(session_factory, player) == 12_000


@pytest.mark.parametrize(("hours_left", "refunded"), [(13, 12_000), (11, 0)])
async def test_leaving_in_the_bot(
    client, db, session_factory, people, monkeypatch, hours_left, refunded,  # noqa: F811
):
    monkeypatch.setattr(settings, "bot_secret", "s3cret")
    organizer, player = people
    t = await _paid_game(db, organizer, player, hours_left, refund_deadline_hours=12)
    r = await client.post(
        "/internal/leave-from-callback",
        json={"telegram_id": player.telegram_id, "tournament_code": t.entry_code},
        headers={"X-Bot-Secret": "s3cret"},
    )
    assert r.status_code == 200
    assert await _balance(session_factory, player) == refunded


async def test_no_refund_when_leaving_is_refused(client, db, session_factory, people):  # noqa: F811
    organizer, player = people
    t = await _paid_game(db, organizer, player, 48)
    t.status = TournamentStatus.active
    await db.commit()
    client.user = player
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 400
    assert await _balance(session_factory, player) == 0


def test_club_default_depends_on_the_start_time(monkeypatch):
    monkeypatch.setattr(settings, "refund_deadline_hours", 5)
    monkeypatch.setattr(settings, "refund_deadline_morning_hours", 24)
    for start, own, hours in (
        ("08:00:00", None, 24), ("11:59", None, 24), ("12:00", None, 5), ("19:30:00", None, 5),
        ("08:00", 8, 8), ("19:00", 0, 0),
    ):
        game = Tournament(start_time=start, format_settings={"refund_deadline_hours": own})
        assert refund_deadline_hours(game) == hours, start


async def test_setting_is_saved_and_checked(client, people):  # noqa: F811
    client.user = people[0]
    body = {
        "title": "Т", "format": "americano", "date": "2027-03-10", "start_time": "19:00",
        "venue_name": "x", "courts_count": 1, "min_level": "D-", "max_level": "C+",
        "format_settings": {"participation_price_aed": 100, "refund_deadline_hours": 8},
    }
    r = await client.post("/tournaments/", json=body)
    assert r.json()["refund_deadline_hours"] == 8
    until = datetime.fromisoformat(r.json()["refund_until"])
    assert until == datetime(2027, 3, 10, 11, tzinfo=tournament_tz())
    body["format_settings"]["refund_deadline_hours"] = -1
    assert (await client.post("/tournaments/", json=body)).status_code == 422


async def test_rules(client, people):  # noqa: F811
    admin, player = people
    client.user = player
    assert (await client.get("/rules")).json() == {"ru": None, "en": None}
    assert (await client.put("/rules", json={"ru": "x", "en": "y"})).status_code == 403
    client.user = admin
    for ru, en in ((" Без опозданий. ", "Be on time"), ("Новые правила", "")):
        assert (await client.put("/rules", json={"ru": ru, "en": en})).status_code == 200
    client.user = player
    assert (await client.get("/rules")).json() == {"ru": "Новые правила", "en": ""}
