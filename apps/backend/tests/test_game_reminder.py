"""The reminder two hours before a game."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.domains.accounting.models import AccountingEntry
from app.domains.payments.models.receipt import PaymentReceipt
from app.models.outbox import Outbox
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository
from app.services.game_reminder import process_game_reminders, remind_at

LINK = "https://pay.ziina.com/Bloomcup/x?source=app"
MAP = "https://maps.app.goo.gl/HnAKrg3Q?g_st=ic"
START = datetime(2027, 3, 10, 14, 45, tzinfo=UTC)  # 18:45 in Dubai
DUE = START - timedelta(hours=2)


@pytest.fixture(autouse=True)
def _config(monkeypatch):
    for name, value in {
        "tournament_timezone": "Asia/Dubai", "game_reminder_hours": 2,
        "attendance_confirm_hours": 0, "ziina_api_key": "", "ziina_link": "", "ziina_2_link": "",
    }.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
async def game(db, make_user):
    organizer = await make_user(first_name="Org", role="admin")

    async def _make(*players, statuses=(), **settings_):
        t = Tournament(
            title="Пары <A>", format=TournamentFormat.americano, status=TournamentStatus.registration,
            date="2027-03-10", start_time="18:45:00", organizer_id=organizer.id,
            venue_name="Padel Park", description=f"18:45–20:15\n{MAP}", courts_count=2,
            min_level="D-", max_level="C+", max_participants=8,
            format_settings={"participation_price_aed": 150, **settings_},
        )
        db.add(t)
        await db.flush()
        for i, p in enumerate(players):
            status = statuses[i] if i < len(statuses) else "confirmed"
            db.add(TournamentParticipant(tournament_id=t.id, user_id=p.id, status=status))
        await db.commit()
        return t

    return _make


async def _tick(session_factory, now) -> int:
    async with session_factory() as s:
        n = await process_game_reminders(s, now)
        await s.commit()
        return n


async def _sent(session_factory) -> dict[int, dict]:
    async with session_factory() as s:
        return {r.payload["chat_id"]: r.payload for r in (await s.scalars(select(Outbox))).all()}


def _labels(message) -> list[str]:
    return [b["text"] for row in message["reply_markup"]["inline_keyboard"] for b in row]


async def test_everybody_gets_the_time_and_place_the_unpaid_the_link(
    db, session_factory, make_user, game
):
    unpaid, paid, partly, checked, english, waiting, by_hand = [
        await make_user(first_name=n) for n in ("U", "P", "H", "C", "E", "W", "M")
    ]
    english.language, by_hand.telegram_id = "en", -5
    t = await game(
        unpaid, paid, partly, checked, english, by_hand, waiting,
        statuses=["confirmed"] * 6 + ["waitlisted"], payment_link=LINK,
    )
    for user, amount in ((paid, 15_000), (partly, 5_000)):
        db.add(AccountingEntry(
            kind="fee", tournament_id=t.id, category="other", title="x", amount=amount,
            player_id=user.id, is_paid=True, occurred_on=DUE.date(), created_by_id=t.organizer_id,
        ))
    db.add(PaymentReceipt(
        user_id=checked.id, tournament_id=t.id, status="review", file_id="", file_kind="none",
        sha256="", found={}, problems=[],
    ))
    await db.commit()

    assert await _tick(session_factory, DUE - timedelta(minutes=1)) == 0
    assert await _tick(session_factory, DUE) == 5
    assert await _tick(session_factory, DUE + timedelta(minutes=1)) == 0  # once
    sent = await _sent(session_factory)
    assert set(sent) == {u.telegram_id for u in (unpaid, paid, partly, checked, english)}

    m = sent[unpaid.telegram_id]
    assert "Пары &lt;A&gt;" in m["text"] and "10.03 в 18:45" in m["text"]
    assert f'<a href="{MAP}">Padel Park</a>' in m["text"]
    assert "Взнос 150 AED ещё не оплачен" in m["text"]
    assert _labels(m) == ["Оплатить", "Я оплатил(а)", "Наличными на месте", "Открыть турнир"]
    assert m["reply_markup"]["inline_keyboard"][0][0]["url"] == LINK
    assert "Взнос" not in sent[paid.telegram_id]["text"]
    assert _labels(sent[paid.telegram_id]) == ["Открыть турнир"]
    assert "Взнос 100 AED" in sent[partly.telegram_id]["text"]
    assert "проверяет" in sent[checked.telegram_id]["text"]
    assert _labels(sent[checked.telegram_id]) == ["Открыть турнир"]
    assert "not paid yet" in sent[english.telegram_id]["text"]
    assert _labels(sent[english.telegram_id])[0] == "Pay"


async def test_who_pays_in_cash_is_not_sent_to_the_link(db, session_factory, make_user, game):
    p = await make_user(first_name="P")
    t = await game(p, payment_link=LINK)
    row = await db.scalar(select(TournamentParticipant).where(TournamentParticipant.tournament_id == t.id))
    row.pays_cash = True
    await db.commit()
    await _tick(session_factory, DUE)
    m = (await _sent(session_factory))[p.telegram_id]
    assert "150 AED: вы выбрали наличные" in m["text"] and _labels(m) == ["Открыть турнир"]


async def test_without_a_link_the_fee_is_paid_on_site(session_factory, make_user, game):
    p = await make_user(first_name="P")
    await game(p)
    await _tick(session_factory, DUE)
    m = (await _sent(session_factory))[p.telegram_id]
    assert "на месте" in m["text"] and _labels(m) == ["Открыть турнир"]


async def test_moved_game_is_reminded_of_again(session_factory, make_user, game):
    t = await game(await make_user(first_name="P"))
    assert await _tick(session_factory, DUE) == 1
    async with session_factory() as s:
        repo = TournamentRepository(s)
        old = await repo.get(t.id)
        await repo.update(
            old, title=old.title, description=None, format=old.format, booking_date=old.date,
            start_time="20:45:00", venue_name=old.venue_name, courts_count=2, min_level="D-",
            max_level="C+", format_settings=old.format_settings,
        )
    assert await _tick(session_factory, DUE + timedelta(hours=1)) == 0
    assert await _tick(session_factory, DUE + timedelta(hours=2)) == 1


@pytest.mark.parametrize("change", ["late", "off", "draft", "cancelled"])
async def test_no_reminder(db, session_factory, make_user, game, monkeypatch, change):
    t = await game(await make_user(first_name="P"))
    if change == "off":
        monkeypatch.setattr(settings, "game_reminder_hours", 0)
    elif change != "late":
        t.status = TournamentStatus(change)
        await db.commit()
    now = START - timedelta(minutes=10) if change == "late" else DUE
    assert await _tick(session_factory, now) == 0


@pytest.mark.parametrize(("start", "reminder"), [
    ("14:45", "12:45"), ("05:30", "04:00"), ("04:00", "03:00"), ("18:30", "16:30"),
])
def test_not_at_night(start, reminder):
    """UTC times; 08:00 in Dubai is 04:00."""
    at = datetime.fromisoformat(f"2027-03-10T{start}:00+00:00")
    assert remind_at(at).strftime("%H:%M") == reminder
