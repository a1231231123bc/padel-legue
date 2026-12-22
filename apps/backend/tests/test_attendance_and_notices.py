"""Group notices about roster changes and attendance confirmation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.domains.tournaments.timeutil import tournament_start_utc
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentFormat, TournamentStatus
from app.repositories.tournament import TournamentRepository
from app.services import telegram_notifications
from app.services.attendance import ask_at, confirm_attendance, process_attendance, report_at
from app.services.outbox_handlers import _build_send_payload

CHAT = -100500
THREAD = 7
DATE, TIME = "2027-03-10", "19:00:00"  # 15:00 UTC in Dubai
START = datetime(2027, 3, 10, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _config(monkeypatch):
    async def _no_send(**_kwargs):
        return None

    monkeypatch.setattr(settings, "tournament_timezone", "Asia/Dubai")
    monkeypatch.setattr(settings, "attendance_confirm_hours", 10)
    monkeypatch.setattr(settings, "attendance_report_hours", 3)
    monkeypatch.setattr(settings, "bot_secret", "s3cret")
    monkeypatch.setattr(telegram_notifications, "edit_telegram_message", _no_send)


@pytest.fixture
async def organizer(make_user):
    return await make_user(
        first_name="Org", role="admin", community_chat_id=CHAT, community_chat_thread_id=THREAD
    )


@pytest.fixture
async def make_tournament(db, organizer):
    async def _make(places=4, date=DATE, start_time=TIME, status=TournamentStatus.registration):
        t = Tournament(
            title="Кубок <A>", format=TournamentFormat.americano, status=status,
            date=date, start_time=start_time, organizer_id=organizer.id, venue_name="Bloom",
            courts_count=1, min_level="D-", max_level="C+", format_settings={},
            max_participants=places,
        )
        db.add(t)
        await db.commit()
        return t

    return _make


@pytest.fixture
async def client(session_factory):
    """HTTP client; ``client.user`` is the signed-in user."""
    async def _db():
        async with session_factory() as s:
            yield s
            await s.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t/api/v1") as c:
        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = lambda: c.user
        yield c
    app.dependency_overrides.clear()


async def _sent(session_factory, chat_id=CHAT) -> list[dict]:
    async with session_factory() as s:
        rows = (await s.execute(select(Outbox).order_by(Outbox.id))).scalars().all()
        return [r.payload for r in rows if r.payload["chat_id"] == chat_id]


async def _tick(session_factory, now) -> int:
    async with session_factory() as s:
        n = await process_attendance(s, now)
        await s.commit()
        return n


async def _join(session_factory, t, user):
    async with session_factory() as s:
        repo = TournamentRepository(s)
        return await repo.join(await repo.get(t.id), user.id)


async def test_group_hears_about_join_waitlist_leave(
    client, session_factory, make_tournament, make_user
):
    t = await make_tournament(places=1)
    anna, boris = await make_user(first_name="Анна <3"), await make_user(first_name="Борис")
    for client.user in (anna, boris):
        assert (await client.post(f"/tournaments/join/{t.entry_code}")).status_code == 200
    client.user = anna
    # Used to be a 500 whenever somebody was on the wait list.
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200

    joined, waiting, left = await _sent(session_factory)
    assert joined["text"] == "✅ Новая запись: <b>Анна &lt;3</b>\n🎾 Кубок &lt;A&gt; · 1/1"
    assert joined["message_thread_id"] == THREAD
    assert "В листе ожидания: <b>Борис</b>" in waiting["text"]
    assert "Запись отменена: <b>Анна" in left["text"]
    assert "Место предложено из листа ожидания: <b>Борис</b>" in left["text"]
    # ...and Boris himself is told.
    assert any("Место освободилось" in p["text"]
               for p in await _sent(session_factory, boris.telegram_id))


async def test_bot_decline_notifies_group_and_next_in_line(
    client, session_factory, make_tournament, make_user
):
    t = await make_tournament(places=1)
    anna, boris = await make_user(first_name="Анна"), await make_user(first_name="Борис")
    await _join(session_factory, t, anna)
    await _join(session_factory, t, boris)
    resp = await client.post(
        "/internal/leave-from-callback",
        json={"telegram_id": anna.telegram_id, "tournament_code": t.entry_code},
        headers={"X-Bot-Secret": "s3cret"},
    )
    assert resp.status_code == 200
    (notice,) = await _sent(session_factory)
    assert "Анна" in notice["text"] and "Борис" in notice["text"]
    assert await _sent(session_factory, boris.telegram_id)


async def test_no_notice_without_linked_chat(
    client, db, organizer, session_factory, make_tournament, make_user
):
    organizer.community_chat_id = None
    await db.commit()
    t = await make_tournament()
    client.user = await make_user()
    assert (await client.post(f"/tournaments/join/{t.entry_code}")).status_code == 200
    assert not await _sent(session_factory)


async def test_ask_once_then_report_only_silent_players(
    client, organizer, session_factory, make_tournament, make_user
):
    t = await make_tournament()
    yes, silent = await make_user(first_name="Да"), await make_user(first_name="Молчун")
    by_hand = await make_user(first_name="Гость", telegram_id=-5)
    for u in (yes, silent, by_hand):
        await _join(session_factory, t, u)

    assert await _tick(session_factory, START - timedelta(hours=10, minutes=1)) == 0
    assert await _tick(session_factory, START - timedelta(hours=10)) == 2
    assert await _tick(session_factory, START - timedelta(hours=9)) == 0
    (dm,) = await _sent(session_factory, yes.telegram_id)
    buttons = _build_send_payload(dm)["reply_markup"]["inline_keyboard"][0]
    assert [b["callback_data"] for b in buttons] == [
        f"attend:yes:{t.entry_code}", f"attend:no:{t.entry_code}",
    ]

    body = {"telegram_id": yes.telegram_id, "tournament_code": t.entry_code}
    for already in (False, True):
        r = await client.post(
            "/internal/confirm-attendance", json=body, headers={"X-Bot-Secret": "s3cret"}
        )
        assert r.json() == {"ok": True, "already_confirmed": already, "language": "ru"}

    for _ in range(2):  # the second tick must not repeat the list
        await _tick(session_factory, START - timedelta(hours=3))
    (group,) = await _sent(session_factory)
    assert f'tg://user?id={silent.telegram_id}">Молчун' in group["text"]
    assert "Да</a>" not in group["text"] and "Гость" not in group["text"]
    (org_dm,) = await _sent(session_factory, organizer.telegram_id)
    assert "Молчун" in org_dm["text"] and "Гость" in org_dm["text"]


async def test_late_signup_counts_as_confirmed(session_factory, make_tournament, make_user):
    soon = datetime.now(UTC) + timedelta(hours=1)
    local = soon.astimezone(ZoneInfo("Asia/Dubai"))
    t = await make_tournament(date=local.strftime("%Y-%m-%d"), start_time=local.strftime("%H:%M:%S"))
    p = await _join(session_factory, t, await make_user())
    assert p.attendance_confirmed_at is not None
    assert await _tick(session_factory, datetime.now(UTC)) == 0
    assert not await _sent(session_factory)


async def test_freshly_asked_players_get_time_to_answer(
    session_factory, make_tournament, make_user
):
    t = await make_tournament()
    await _join(session_factory, t, await make_user())
    now = START - timedelta(hours=2)  # e.g. the server was down at the 10 hour mark
    assert await _tick(session_factory, now) == 1
    assert not await _sent(session_factory)
    await _tick(session_factory, now + timedelta(minutes=31))
    assert len(await _sent(session_factory)) == 1


async def test_moved_start_asks_again(session_factory, make_tournament, make_user):
    t = await make_tournament()
    await _join(session_factory, t, await make_user())
    assert await _tick(session_factory, START - timedelta(hours=10)) == 1
    async with session_factory() as s:
        repo = TournamentRepository(s)
        cur = await repo.get(t.id)
        await repo.update(
            cur, title=cur.title, description=None, format=cur.format, booking_date="2027-03-11",
            start_time=TIME, venue_name="Bloom", courts_count=1, min_level="D-", max_level="C+",
            format_settings={},
        )
    assert await _tick(session_factory, START - timedelta(hours=9)) == 0
    assert await _tick(session_factory, START + timedelta(hours=14)) == 1


async def test_waitlisted_and_strangers_cannot_confirm(
    db, session_factory, make_tournament, make_user
):
    t = await make_tournament(places=1)
    await _join(session_factory, t, await make_user())
    waiting, stranger = await make_user(), await make_user()
    await _join(session_factory, t, waiting)
    async with session_factory() as s:
        cur = await TournamentRepository(s).get(t.id)
        for u in (waiting, stranger):
            with pytest.raises(ValueError):
                await confirm_attendance(s, cur, u.id)


@pytest.mark.parametrize(
    ("start_time", "ask", "report"),
    [
        ("19:00:00", "10 09:00", "10 16:00"),
        ("12:00:00", "09 21:00", "10 09:00"),  # 02:00 → the evening before
        ("08:00:00", "09 21:00", "10 07:00"),
        ("10:00:00", "09 21:00", "10 08:00"),
    ],
)
def test_no_messages_at_night(start_time, ask, report):
    start = tournament_start_utc(DATE, start_time)
    dubai = timedelta(hours=4)
    assert (ask_at(start) + dubai).strftime("%d %H:%M") == ask
    assert (report_at(start) + dubai).strftime("%d %H:%M") == report


def test_steps_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "attendance_confirm_hours", 0)
    assert ask_at(START) is None and report_at(START) is None
