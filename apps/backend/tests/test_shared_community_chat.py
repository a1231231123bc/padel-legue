"""One community chat for the whole club: a single /link serves every organizer."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.main import app
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository
from app.routers import tournaments
from app.services import telegram_notifications
from app.services.telegram_notifications import format_community_announcement

APP_CHAT, CLUB_CHAT = -1001, -1002


@pytest.fixture
async def calls(monkeypatch):
    calls = []

    async def _send(**kwargs):
        calls.append(("send", kwargs["chat_id"], kwargs.get("message_thread_id")))
        return 77

    async def _edit(**kwargs):
        calls.append(("edit", kwargs["chat_id"], kwargs["message_id"]))

    async def _delete(**kwargs):
        calls.append(("delete", kwargs["chat_id"], kwargs["message_id"]))

    monkeypatch.setattr(tournaments, "delete_telegram_message", _delete)
    monkeypatch.setattr(telegram_notifications, "send_telegram_message", _send)
    monkeypatch.setattr(telegram_notifications, "edit_telegram_message", _edit)
    monkeypatch.setattr(settings, "community_chat_shared", True)
    monkeypatch.setattr(settings, "bot_secret", "s3cret")
    return calls


@pytest.fixture
async def client(session_factory):
    async def _db():
        async with session_factory() as s:
            yield s
            await s.commit()

    async def _user():
        async with session_factory() as s:
            return await s.get(type(c.user), c.user.id)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t/api/v1") as c:
        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = _user
        yield c
    app.dependency_overrides.clear()


async def _link(client, user, chat_id, thread_id=None, auto=False):
    return await client.post(
        "/internal/organizer-community-chat",
        json={"telegram_id": user.telegram_id, "chat_id": chat_id, "message_thread_id": thread_id,
              "auto": auto},
        headers={"X-Bot-Secret": "s3cret"},
    )


async def _open_game(client, user) -> int:
    client.user = user
    r = await client.post("/tournaments/", json={
        "title": "Игра", "format": "americano", "date": "2027-03-10", "start_time": "19:00",
        "venue_name": "Bloom", "courts_count": 1, "min_level": "D-", "max_level": "C+",
        "format_settings": {"participation_price_aed": 120},
    })
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert (await client.post(f"/tournaments/{tid}/open")).status_code == 200
    return tid


async def test_one_link_serves_every_admin(client, calls, make_user):
    pavel, david = await make_user(role="admin"), await make_user(role="admin")
    player = await make_user()
    # A player cannot redirect the club's posts through the profile API.
    client.user = player
    await client.patch("/users/me", json={"community_chat_id": -666})
    await _open_game(client, david)
    assert calls == []

    assert (await _link(client, player, -666)).status_code == 403
    assert (await _link(client, pavel, APP_CHAT, 7)).json()["shared"] is True
    game = await _open_game(client, david)
    assert calls == [("send", APP_CHAT, 7)]
    assert (await client.get("/users/me")).json()["community_chat_id"] == APP_CHAT
    client.user = player
    await client.post(f"/tournaments/{game}/leave")
    entry = (await client.get(f"/tournaments/{game}")).json()["entry_code"]
    assert (await client.post(f"/tournaments/join/{entry}")).status_code == 200
    assert calls[-1] == ("edit", APP_CHAT, 77)

    # The latest /link wins, and posts of the old chat are not edited in the new one.
    calls.clear()
    await _link(client, david, CLUB_CHAT)
    assert (await client.post(f"/tournaments/{game}/leave")).status_code == 200
    assert calls == []
    await _open_game(client, pavel)
    assert calls == [("send", CLUB_CHAT, None)]

    # Any admin can unlink it for everybody.
    calls.clear()
    client.user = pavel
    await client.patch("/users/me", json={"community_chat_id": None})
    await _open_game(client, david)
    assert calls == []


async def test_open_game_can_be_posted_later_and_again(client, calls, make_user, monkeypatch):
    pavel, david, player = await make_user(role="admin"), await make_user(role="admin"), await make_user()
    game = await _open_game(client, david)  # no group yet, so no post
    url = f"/tournaments/{game}/announce"
    assert (await client.post(url)).status_code == 409
    assert (await client.get(f"/tournaments/{game}")).json()["announced"] is False

    await _link(client, pavel, APP_CHAT, 7)
    client.user = player
    assert (await client.post(url)).status_code == 403
    client.user = pavel  # any admin, not only the creator
    r = await client.post(url)
    assert r.status_code == 200 and r.json()["announced"] is True
    assert calls == [("send", APP_CHAT, 7)]

    # Again: the new post replaces the old one.
    calls.clear()
    assert (await client.post(url)).status_code == 200
    assert calls == [("send", APP_CHAT, 7), ("delete", APP_CHAT, 77)]

    # Telegram refused: the old post stays.
    calls.clear()

    async def _refused(**_kwargs):
        return None

    monkeypatch.setattr(telegram_notifications, "send_telegram_message", _refused)
    assert (await client.post(url)).status_code == 502
    assert calls == []
    assert (await client.get(f"/tournaments/{game}")).json()["announced"] is True

    await client.post(f"/tournaments/{game}/cancel")
    assert (await client.post(url)).status_code == 400


async def test_adding_the_bot_links_the_group(client, calls, make_user):
    pavel, david, player = await make_user(role="admin"), await make_user(role="admin"), await make_user()
    assert (await _link(client, player, -666, auto=True)).status_code == 403
    assert (await _link(client, pavel, APP_CHAT, auto=True)).json()["ok"] is True
    # A topic chosen with /link survives adding the bot again.
    await _link(client, pavel, APP_CHAT, 7)
    await _link(client, david, APP_CHAT, auto=True)
    game = await _open_game(client, david)
    assert calls == [("send", APP_CHAT, 7)]

    # The group becomes a supergroup and gets a new id.
    r = await client.post(
        "/internal/community-chat-moved", json={"old_chat_id": APP_CHAT, "new_chat_id": CLUB_CHAT},
        headers={"X-Bot-Secret": "s3cret"},
    )
    assert r.status_code == 200
    calls.clear()
    entry = (await client.get(f"/tournaments/{game}")).json()["entry_code"]
    assert (await client.post(f"/tournaments/join/{entry}")).status_code == 200
    assert calls == []
    await _open_game(client, pavel)
    assert calls == [("send", CLUB_CHAT, 7)]


async def test_without_the_setting_chats_stay_personal(client, calls, make_user, monkeypatch):
    monkeypatch.setattr(settings, "community_chat_shared", False)
    pavel, david = await make_user(role="admin"), await make_user(role="admin")
    assert (await _link(client, pavel, CLUB_CHAT, auto=True)).json() == {"ok": False}
    await _link(client, pavel, APP_CHAT)
    await _open_game(client, david)
    assert calls == []
    await _open_game(client, pavel)
    assert calls == [("send", APP_CHAT, None)]


async def test_roster_shows_level_and_rating(db, session_factory, make_user):
    organizer = await make_user(role="admin")
    # The level comes from the rating, not from the self-assessed one.
    anna = await make_user(first_name="Анна", level="C", rating=4.017)
    boris = await make_user(first_name="Борис", last_name="Б", level="D", rating=2.25)
    t = Tournament(
        title="Игра", format=TournamentFormat.americano, status=TournamentStatus.registration,
        date="2027-03-10", start_time="19:00", organizer_id=organizer.id, venue_name="x",
        courts_count=1, min_level="D-", max_level="C+", max_participants=4, format_settings={},
    )
    db.add(t)
    await db.flush()
    db.add_all([
        TournamentParticipant(tournament_id=t.id, user_id=anna.id, status="confirmed"),
        TournamentParticipant(tournament_id=t.id, user_id=boris.id, status="waitlisted"),
    ])
    await db.commit()
    async with session_factory() as s:
        repo = TournamentRepository(s)
        text = format_community_announcement(
            t, 1, None, await repo.get_confirmed_participant_names(t.id),
            await repo.get_waitlisted_participant_names(t.id),
        )
    assert "1. 🎾 Анна · C+ 4.02" in text
    assert "1. 🎾 Борис Б · D 2.25" in text
