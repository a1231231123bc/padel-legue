"""Organizer notices about roster changes, attendance, group announcement."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient, Request, Response
from sqlalchemy import select, text

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.domains.tournaments.timeutil import tournament_start_utc
from app.main import app
from app.models.notification import Notification
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentFormat, TournamentStatus
from app.repositories.tournament import TournamentRepository
from app.services import telegram_notifications
from app.services.attendance import ask_at, confirm_attendance, process_attendance, report_at
from app.services.outbox_handlers import _build_send_payload
from app.services.roster_notices import joined_line, notify_organizer

_REAL_EDIT = telegram_notifications.edit_telegram_message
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
    monkeypatch.setattr(settings, "attendance_auto_confirm_hours", 0)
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


async def _sent(session_factory, chat_id) -> list[dict]:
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


async def test_organizer_hears_about_join_waitlist_leave_and_group_does_not(
    client, organizer, session_factory, make_tournament, make_user
):
    t = await make_tournament(places=1)
    anna, boris = await make_user(first_name="Анна <3"), await make_user(first_name="Борис")
    for client.user in (anna, boris):
        assert (await client.post(f"/tournaments/join/{t.entry_code}")).status_code == 200
    client.user = anna
    # Used to be a 500 whenever somebody was on the wait list.
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200

    joined, waiting, left = await _sent(session_factory, organizer.telegram_id)
    assert joined["text"] == (
        "✅ Новая запись: <b>Анна &lt;3</b>\n🎾 Кубок &lt;A&gt; · 1/1\n"
        "🗓 Среда, 10 марта в 19:00\n📍 Bloom"
    )
    assert "В листе ожидания: <b>Борис</b>" in waiting["text"]
    assert "Запись отменена: <b>Анна" in left["text"]
    assert "Место предложено из листа ожидания: <b>Борис</b>" in left["text"]
    # In-app copies are plain text.
    async with session_factory() as s:
        rows = (await s.execute(
            select(Notification).where(Notification.user_id == organizer.id).order_by(Notification.id)
        )).scalars().all()
    assert rows[0].title == "✅ Новая запись: Анна <3"
    # ...and Boris himself is told.
    assert any("Место освободилось" in p["text"]
               for p in await _sent(session_factory, boris.telegram_id))
    assert not await _sent(session_factory, CHAT)


@pytest.mark.parametrize("shared", [True, False])
async def test_admins_of_a_shared_club_are_labelled_as_organizers(
    client, organizer, make_tournament, make_user, monkeypatch, shared
):
    monkeypatch.setattr(settings, "community_chat_shared", shared)
    t = await make_tournament()
    admin = await make_user(first_name="Admin", role="admin")
    player = await make_user(first_name="Анна")
    # Has the god mode switch: a player for the others, even with it on.
    switch = await make_user(first_name="Switch", role="admin", god_mode=True)
    monkeypatch.setattr(settings, "god_mode_telegram_ids", str(switch.telegram_id))
    for client.user in (admin, player, switch):
        assert (await client.post(f"/tournaments/join/{t.entry_code}")).status_code == 200

    game = (await client.get(f"/tournaments/{t.id}")).json()
    labels = {p["user"]["id"]: p["user"]["club_organizer"] for p in game["participants"]}
    assert labels == {admin.id: shared, player.id: False, switch.id: False}
    assert game["organizer"]["id"] == organizer.id


@pytest.mark.parametrize("shared", [True, False])
async def test_every_admin_of_a_shared_club_hears_about_sign_ups(
    client, organizer, session_factory, make_tournament, make_user, monkeypatch, shared
):
    monkeypatch.setattr(settings, "community_chat_shared", shared)
    t = await make_tournament()
    second = await make_user(first_name="Second", role="admin", language="en")
    as_player = await make_user(first_name="Off", role="admin", god_mode=False)
    monkeypatch.setattr(settings, "god_mode_telegram_ids", str(as_player.telegram_id))
    gone = await make_user(first_name="Gone", role="admin", is_active=False)
    anna = await make_user(first_name="Анна")
    # The second admin's own sign-up is news to the organizer only.
    for client.user in (anna, second):
        assert (await client.post(f"/tournaments/join/{t.entry_code}")).status_code == 200
    client.user = anna
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200

    def notices(rows):
        return [p["text"] for p in rows if "Анна" in p["text"] or "Second" in p["text"]]

    assert len(notices(await _sent(session_factory, organizer.telegram_id))) == 3
    texts = notices(await _sent(session_factory, second.telegram_id))
    assert len(texts) == (2 if shared else 0)
    if shared:
        assert "New sign-up" in texts[0]
    for user in (as_player, gone):
        assert not await _sent(session_factory, user.telegram_id)
    assert not await _sent(session_factory, CHAT)


@pytest.mark.parametrize(("lang", "venue", "expected"), [
    ("ru", "Корт <1>", "\n🗓 Четверг, 24 декабря в 19:30\n📍 Корт &lt;1&gt;"),
    ("en", "", "\n🗓 Thursday, 24 December at 19:30"),
])
async def test_organizer_notice_tells_which_game(
    organizer, session_factory, make_tournament, make_user, lang, venue, expected
):
    t = await make_tournament()
    anna = await make_user(first_name="Анна")
    async with session_factory() as s:
        game = await TournamentRepository(s).get(t.id)
        game.date, game.start_time, game.venue_name = "2026-12-24", "19:30", venue
        game.organizer.language = lang
        await notify_organizer(s, game, joined_line(anna))
        await s.commit()
    (notice,) = await _sent(session_factory, organizer.telegram_id)
    assert notice["text"].endswith(f"· 0/{t.max_participants}{expected}")


async def test_bot_decline_notifies_organizer_and_next_in_line(
    client, organizer, session_factory, make_tournament, make_user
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
    (notice,) = await _sent(session_factory, organizer.telegram_id)
    assert "Анна" in notice["text"] and "Борис" in notice["text"]
    assert await _sent(session_factory, boris.telegram_id)
    assert not await _sent(session_factory, CHAT)


async def test_roster_edits_reach_the_organizer_only(
    client, organizer, session_factory, make_tournament, make_user
):
    t = await make_tournament()
    bystander, anna = await make_user(first_name="Зритель"), await make_user(first_name="Анна")
    boris = await make_user(first_name="Борис")
    await _join(session_factory, t, bystander)
    client.user = await make_user(first_name="Admin2", role="admin")
    base = f"/tournaments/{t.id}/participants"
    assert (await client.post(f"{base}/manual", json={"user_id": anna.id})).status_code == 200
    r = await client.post(f"{base}/{anna.id}/replace", json={"new_user_id": boris.id})
    assert r.status_code == 200
    assert (await client.post(f"{base}/{boris.id}/kick")).status_code == 200

    texts = [p["text"] for p in await _sent(session_factory, organizer.telegram_id)]
    assert [x.split(":")[0] for x in texts] == [
        "✅ Новая запись", "♻️ Замена", "⛔ Админ убрал из состава",
    ]
    assert not await _sent(session_factory, bystander.telegram_id)
    assert not await _sent(session_factory, CHAT)

    client.user = organizer  # no message about one's own action
    assert (await client.post(f"{base}/manual", json={"user_id": anna.id})).status_code == 200
    assert len(await _sent(session_factory, organizer.telegram_id)) == 3


def _form(**overrides) -> dict:
    return {
        "title": "Игра", "format": "americano", "date": DATE, "start_time": "19:00",
        "venue_name": "Bloom <1>", "courts_count": 1, "min_level": "D-", "max_level": "C+",
        "description": "Мячи & вода",
        "format_settings": {"participation_price_aed": 120, **overrides},
    }


async def test_announcement_text_can_be_edited(
    client, organizer, session_factory, make_tournament, make_user, monkeypatch
):
    posted, edited = [], []

    async def _send(**kwargs):
        posted.append(kwargs)
        return 77

    async def _edit(**kwargs):
        edited.append(kwargs)

    monkeypatch.setattr(telegram_notifications, "send_telegram_message", _send)
    monkeypatch.setattr(telegram_notifications, "edit_telegram_message", _edit)
    client.user = organizer

    standard = (await client.post("/tournaments/announcement-text", json=_form())).json()["text"]
    for part in ("🏆 Игра\n", "Среда, 10 марта в 19:00", "Bloom <1>", "120 AED", "D- / C+", "Мячи & вода"):
        assert part in standard

    mine = "Играем <вечером>!"
    r = await client.post("/tournaments/", json=_form(announcement_text=f"  {mine} "))
    assert r.json()["format_settings"]["announcement_text"] == mine
    tid = r.json()["id"]
    assert (await client.post(f"/tournaments/{tid}/open")).status_code == 200
    (post,) = posted
    assert post["chat_id"] == CHAT and post["message_thread_id"] == THREAD
    assert post["button_text"] == "Записаться"
    assert post["text"].startswith("Играем &lt;вечером&gt;!\n\n<b>[□□□□] 0/4</b>")
    assert "120 AED" not in post["text"]

    # Editing the game updates the post in place; blank brings the standard text back.
    r = await client.patch(f"/tournaments/{tid}", json=_form(announcement_text=""))
    assert r.status_code == 200 and "announcement_text" not in r.json()["format_settings"]
    assert len(posted) == 1 and edited[-1]["message_id"] == 77
    assert "<b>🏆 Игра</b>" in edited[-1]["text"]
    assert "120 AED" in edited[-1]["text"] and "Bloom &lt;1&gt;" in edited[-1]["text"]

    r = await client.post("/tournaments/", json=_form(announcement_text="я" * 1501))
    assert r.status_code == 422


async def test_english_organizer_gets_english_texts(
    client, session_factory, make_tournament, make_user, organizer, db
):
    organizer.language = "en"
    await db.commit()
    client.user = organizer
    standard = (await client.post("/tournaments/announcement-text", json=_form())).json()["text"]
    assert "Wednesday, 10 March" in standard and "Открыта" not in standard

    t = await make_tournament()
    client.user = await make_user(first_name="Anna")
    await _join(session_factory, t, client.user)
    assert (await client.post(f"/tournaments/{t.id}/leave")).status_code == 200
    dm = (await _sent(session_factory, organizer.telegram_id))[-1]
    assert "Anna" in dm["text"] and "Запись отменена" not in dm["text"]
    assert dm["button_text"] == "Open tournament"
    assert not await _sent(session_factory, CHAT)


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
    (org_dm,) = await _sent(session_factory, organizer.telegram_id)
    assert f'tg://user?id={silent.telegram_id}">Молчун' in org_dm["text"]
    assert "Да</a>" not in org_dm["text"] and "Гость" in org_dm["text"]
    assert not await _sent(session_factory, CHAT)


async def test_silent_players_are_confirmed_automatically(
    client, db, organizer, session_factory, make_tournament, make_user, monkeypatch
):
    monkeypatch.setattr(settings, "attendance_confirm_hours", 24)
    monkeypatch.setattr(settings, "attendance_auto_confirm_hours", 10)
    t = await make_tournament()
    yes, silent, offered = [await make_user(first_name=n) for n in ("Да", "Молчун", "Резерв")]
    for u in (yes, silent, offered):
        await _join(session_factory, t, u)
    await db.execute(text("UPDATE tournament_participants SET status = 'invited' WHERE user_id = :u"),
                     {"u": offered.id})
    await db.commit()

    assert await _tick(session_factory, START - timedelta(hours=24, minutes=1)) == 0
    assert await _tick(session_factory, START - timedelta(hours=24)) == 2

    async def confirmed():
        async with session_factory() as s:
            return {p.user_id for p in (await TournamentRepository(s).get(t.id)).participants
                    if p.attendance_confirmed_at}

    async with session_factory() as s:
        await confirm_attendance(s, await TournamentRepository(s).get(t.id), yes.id)
        await s.commit()
    await _tick(session_factory, START - timedelta(hours=10, minutes=1))
    assert await confirmed() == {yes.id}
    for hours in (10, 3):
        await _tick(session_factory, START - timedelta(hours=hours))
    assert await confirmed() == {yes.id, silent.id}
    assert len(await _sent(session_factory, silent.telegram_id)) == 1
    assert not await _sent(session_factory, organizer.telegram_id)

    # Refusing still works afterwards, and the organizer hears about it.
    r = await client.post(
        "/internal/leave-from-callback", headers={"X-Bot-Secret": "s3cret"},
        json={"telegram_id": silent.telegram_id, "tournament_code": t.entry_code},
    )
    assert r.status_code == 200
    (org_dm,) = await _sent(session_factory, organizer.telegram_id)
    assert "Молчун" in org_dm["text"]


async def test_late_signup_counts_as_confirmed(organizer, session_factory, make_tournament, make_user):
    soon = datetime.now(UTC) + timedelta(hours=1)
    local = soon.astimezone(ZoneInfo("Asia/Dubai"))
    t = await make_tournament(date=local.strftime("%Y-%m-%d"), start_time=local.strftime("%H:%M:%S"))
    p = await _join(session_factory, t, await make_user())
    assert p.attendance_confirmed_at is not None
    assert await _tick(session_factory, datetime.now(UTC)) == 0
    assert not await _sent(session_factory, organizer.telegram_id)


async def test_freshly_asked_players_get_time_to_answer(
    organizer, session_factory, make_tournament, make_user
):
    t = await make_tournament()
    await _join(session_factory, t, await make_user())
    now = START - timedelta(hours=2)  # e.g. the server was down at the 10 hour mark
    assert await _tick(session_factory, now) == 1
    assert not await _sent(session_factory, organizer.telegram_id)
    await _tick(session_factory, now + timedelta(minutes=31))
    assert len(await _sent(session_factory, organizer.telegram_id)) == 1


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


async def test_announcement_image(client, organizer, db, session_factory, make_user, monkeypatch):
    calls = []

    class _FakeTelegram(AsyncClient):
        async def post(self, url, *, json):
            calls.append((url.rsplit("/", 1)[1], json))
            return Response(200, json={"ok": True, "result": {"message_id": 77}},
                            request=Request("POST", url))

    # The module-wide fixture stubs editing; this test looks at the real payload.
    monkeypatch.setattr(telegram_notifications, "edit_telegram_message", _REAL_EDIT)
    monkeypatch.setattr(telegram_notifications.httpx, "AsyncClient", _FakeTelegram)
    monkeypatch.setattr(settings, "webapp_url", "https://bloom.example/app/")

    jpeg = b"\xff\xd8\xff\xe0picture"
    client.user = await make_user()
    assert (await client.post("/announcement-images/", content=jpeg)).status_code == 403
    client.user = organizer
    assert (await client.post("/announcement-images/", content=b"<svg/>")).status_code == 400
    too_big = b"\xff\xd8\xff" + b"0" * (2 * 1024 * 1024)
    assert (await client.post("/announcement-images/", content=too_big)).status_code == 413
    token = (await client.post("/announcement-images/", content=jpeg)).json()["token"]

    r = await client.get(f"/announcement-images/{token}.jpg")
    assert r.content == jpeg and r.headers["content-type"] == "image/jpeg"
    assert (await client.get(f"/announcement-images/{'0' * 32}.jpg")).status_code == 404
    r = await client.post("/tournaments/", json=_form(announcement_image="../x"))
    assert r.status_code == 422

    tid = (await client.post("/tournaments/", json=_form(announcement_image=token))).json()["id"]
    assert (await client.post(f"/tournaments/{tid}/open")).status_code == 200
    method, sent = calls[-1]
    assert method == "sendMessage"
    assert sent["link_preview_options"] == {
        "url": f"https://bloom.example/api/v1/announcement-images/{token}.jpg",
        "prefer_large_media": True, "show_above_text": True,
    }

    # An old picture in use survives the next upload's clean-up; an unused one does not.
    unused = (await client.post("/announcement-images/", content=jpeg)).json()["token"]
    await db.execute(text("UPDATE announcement_images SET created_at = now() - interval '2 days'"))
    await db.commit()
    await client.post("/announcement-images/", content=jpeg)
    assert (await client.get(f"/announcement-images/{token}.jpg")).status_code == 200
    assert (await client.get(f"/announcement-images/{unused}.jpg")).status_code == 404

    # Removing the picture updates the post.
    await client.patch(f"/tournaments/{tid}", json=_form(announcement_image=""))
    method, edited = calls[-1]
    assert method == "editMessageText"
    assert edited["link_preview_options"] == {"is_disabled": True}
