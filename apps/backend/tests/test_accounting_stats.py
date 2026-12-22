"""Accounting → Statistics: what is counted and what is left out."""

from datetime import UTC, date, datetime, timedelta

from app.config import settings
from app.domains.accounting.auth import accounting_user
from app.main import app
from app.models.notification import Notification
from app.models.outbox import Outbox
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.services.telegram_notifications import tournament_deep_link
from tests.test_accounting import A, api, world  # noqa: F401 — fixtures


def _dm(chat_id, status="sent", error=None, attempts=0):
    return Outbox(
        kind="telegram.sendMessage", payload={"chat_id": chat_id, "text": "x"},
        status=status, last_error=error, attempts=attempts,
    )


async def _stats(api, **params):  # noqa: F811
    r = await api.get(f"{A}/stats", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_players_and_reach(api, db, world, make_user):  # noqa: F811
    p = world.players
    p[0].language = "ru"
    p[1].photo_url = "https://t.me/i/1.jpg"
    p[1].created_at = datetime.now(UTC) - timedelta(days=3)
    db.add_all(p[:2])
    hand = await make_user(first_name="Вручную", telegram_id=-5)
    db.add_all([
        _dm(p[0].telegram_id, "pending", "Forbidden: bot was blocked by the user", 1),
        _dm(p[0].telegram_id),  # came back since
        _dm(p[1].telegram_id),
        _dm(p[1].telegram_id, "dead", "HTTP 403: Forbidden: bot was blocked by the user", 5),
        _dm(p[2].telegram_id, "pending", "ConnectTimeout: ", 1),  # says nothing about the player
        _dm(-100200, "dead", "chat not found", 5),  # a group, not a player
    ])
    await db.commit()
    s = await _stats(api)
    players = s["players"]
    assert (players["total"], players["came"], players["signed_up"], players["played"]) == (6, 2, 4, 4)
    assert (players["can_write"], players["returned"]) == (1, 0)
    assert [players[k] for k in ("new_today", "new_week", "new_month", "came_without_game")] == [1, 2, 2, 0]
    reasons = {r["id"]: r["reason"] for r in players["unreachable"]}
    assert reasons[p[1].id] == "bot_closed"
    assert reasons[p[2].id] == "never_came"
    assert reasons[hand.id] == "no_telegram"
    assert p[0].id not in reasons
    assert not any(r["waiting_for_game"] for r in players["unreachable"])
    assert s["messages"] == {"sent": 2, "unreachable": 2, "failed": 1, "waiting": 0}
    assert "ConnectTimeout" not in str(s)


async def test_events_games_and_period(api, db, world):  # noqa: F811
    link = tournament_deep_link(world.t.entry_code)
    old = datetime.now(UTC) - timedelta(days=20)
    uid = world.players[0].id

    def event(kind, url=link, at=None):
        return Notification(user_id=uid, type=kind, title="t", link_url=url, **({"created_at": at} if at else {}))

    db.add_all([
        event("tournament_joined"),
        event("tournament_join_pay", f"https://x/#/tournaments/{world.t.entry_code}?pay=1"),
        event("tournament_waitlisted"),
        event("tournament_left"),
        event("tournament_participant_kicked"),
        event("tournament_joined", at=old),
        event("tournament_joined", tournament_deep_link("GONE0000")),  # deleted game
        event("tournament_started"),
    ])
    for status, title in ((TournamentStatus.registration, "Скоро"), (TournamentStatus.draft, "Черновик"),
                          (TournamentStatus.cancelled, "Отмена")):
        db.add(Tournament(
            title=title, organizer_id=world.maria.id, format=TournamentFormat.americano, status=status,
            date=str(date.today() + timedelta(days=3)), start_time="18:00", max_participants=8,
        ))
    await db.flush()
    await db.commit()

    s = await _stats(api)
    assert s["events"] == {"new": 0, "joined": 3, "waitlisted": 1, "left": 1, "left_late": 1, "removed": 1}
    assert sum(d["joined"] for d in s["days"]) == 3
    assert len(s["days"]) in (20, 21, 22)
    assert [g["title"] for g in s["games"]] == ["Скоро", "Кубок"]
    assert (s["games"][1]["players"], s["games"][1]["left"], s["games"][1]["removed"]) == (4, 1, 1)

    week = await _stats(api, **{"from": str(date.today() - timedelta(days=6))})
    assert week["events"]["joined"] == 2
    assert [g["title"] for g in week["games"]] == ["Скоро", "Кубок"]


async def test_leaving_through_the_bot_is_counted(api, db, world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "bot_secret", "s")
    t = Tournament(
        title="Игра", organizer_id=world.maria.id, format=TournamentFormat.americano,
        status=TournamentStatus.registration, date=str(date.today() + timedelta(days=3)),
        start_time="18:00", max_participants=8,
    )
    db.add(t)
    await db.flush()
    db.add(TournamentParticipant(tournament_id=t.id, user_id=world.players[0].id, status="confirmed"))
    await db.commit()
    r = await api.post(
        "/internal/leave-from-callback",
        json={"telegram_id": world.players[0].telegram_id, "tournament_code": t.entry_code},
        headers={"X-Bot-Secret": "s"},
    )
    assert r.status_code == 200, r.text
    s = await _stats(api)
    assert (s["events"]["left"], s["events"]["left_late"]) == (1, 0)  # three days ahead
    assert s["games"][0]["left"] == 1


async def test_admins_only(api, world):  # noqa: F811
    app.dependency_overrides.pop(accounting_user)
    assert (await api.get(f"{A}/stats")).status_code == 401
