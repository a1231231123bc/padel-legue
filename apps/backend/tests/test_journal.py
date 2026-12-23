"""The journal: nothing is missed, nothing is rewritten, only admins read it."""

import csv
import io
from datetime import timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.config import settings
from app.database import Base
from app.domains.accounting.auth import accounting_user
from app.domains.accounting.service import today
from app.domains.journal.models import NOT_TRACKED, TRACKED, JournalEvent
from app.domains.journal.unpaid import record_unpaid
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import TournamentParticipant, TournamentStatus
from app.models.user import User
from app.services.outbox import process_pending

from .conftest import _journal_migration
from .test_accounting import A, _fee, api, world  # noqa: F401 — fixtures

J = f"{A}/journal"


@pytest.fixture(autouse=True)
def real_logins(monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "bot_secret", "bot-secret")


@pytest.fixture
async def club(db, world):  # noqa: F811
    """The same club, but everybody logs in for real; the game is tomorrow."""
    app.dependency_overrides.pop(accounting_user)
    world.t.status = TournamentStatus.registration
    world.t.date = str(today() + timedelta(days=1))
    world.t.max_participants = 8
    await db.commit()
    return world


def _as(user):
    return {"X-Init-Data": f"dev:{user.telegram_id}"}


async def _events(db, subject, **where):
    query = select(JournalEvent).filter_by(subject=subject, **where).order_by(JournalEvent.id)
    return (await db.scalars(query)).all()


async def _read(api, admin, **params):  # noqa: F811
    r = await api.get(J, params=params, headers=_as(admin))
    assert r.status_code == 200, r.text
    return r.json()["rows"]


def test_every_table_is_journalled_or_left_out_on_purpose():
    assert set(Base.metadata.tables) == set(TRACKED) | NOT_TRACKED
    # player_prices came later, with its trigger in its own migration.
    assert {**_journal_migration().TABLES, "player_prices": ()} == TRACKED


async def test_only_admins_read_it(api, club, make_user):  # noqa: F811
    organizer = await make_user(role="organizer", organizer_approved=True)
    for url in (J, f"{J}/export.csv"):
        assert (await api.get(url)).status_code == 401
        for user in (club.players[0], organizer):
            assert (await api.get(url, headers=_as(user))).status_code == 403
        assert (await api.get(url, headers=_as(club.maria))).status_code == 200


async def test_join_and_leave_name_the_person_and_the_place(api, db, club, make_user):  # noqa: F811
    anna = await make_user(first_name="Анна")
    assert (await api.post(f"/tournaments/join/{club.t.entry_code}", headers=_as(anna))).status_code < 300
    assert (await api.post(f"/tournaments/{club.t.id}/leave", headers=_as(anna))).status_code == 200
    rows = await _events(db, "tournament_participants", user_id=anna.id)
    assert [(r.action, r.actor_id, r.source, r.tournament_id) for r in rows if r.action != "update"] == [
        ("insert", anna.id, "app", club.t.id), ("delete", anna.id, "app", club.t.id),
    ]
    titles = [r["title"] for r in await _read(api, club.maria, area="signups", user_id=anna.id)]
    assert titles[0] == "Отказ от игры" and titles[-1] == "Запись на игру"


async def test_refusal_is_kept_with_the_reason(api, db, club):  # noqa: F811
    p = club.players[0]
    r = await api.post(f"/tournaments/join/{club.t.entry_code}", headers=_as(p))
    assert r.status_code >= 400
    [row] = await _read(api, club.maria, area="refusals")
    assert (row["title"], row["who"], row["details"]) == (
        "Не вышло: Записаться на игру", p.full_name, r.json()["detail"],
    )
    assert row["tournament"] == club.t.title


async def test_strangers_do_not_fill_the_journal(api, db, club):  # noqa: F811
    await api.post(f"/tournaments/{club.t.id}/leave")
    await api.post("/internal/leave-from-callback", json={"telegram_id": club.players[0].telegram_id, "tournament_code": "X"})
    await api.post("/payments/webhook", json={"x": 1})
    r = await api.post("/internal/journal", json={"events": [{"direction": "in", "action": "message"}]})
    assert r.status_code == 401
    assert not await _events(db, "request") and not await _events(db, "bot_in")


async def test_fee_and_its_undo(api, db, club):  # noqa: F811
    url = f"{club.url}/fees/{club.players[0].id}"
    fee = (await api.put(url, json={}, headers=_as(club.maria))).json()
    assert (await api.delete(f"{A}/entries/{fee['id']}", headers=_as(club.maria))).status_code == 200
    rows = await _read(api, club.maria, area="money")
    assert [(r["title"], r["who"], r["player"], r["source"]) for r in rows] == [
        ("Отменена запись. Взнос наличными: 250 AED", "Мария", "P0", "бухгалтерия"),
        ("Взнос наличными: 250 AED", "Мария", "P0", "бухгалтерия"),
    ]


async def test_who_did_not_pay_is_written_when_the_game_starts_and_ends(api, db, world):  # noqa: F811
    world.t.status = TournamentStatus.active
    await db.commit()
    await _fee(api, world, 0)
    for _ in range(2):  # every minute, but written once
        await record_unpaid(db)
        await db.commit()
    await _fee(api, world, 1)
    world.t.status = TournamentStatus.completed
    await db.commit()
    await record_unpaid(db)
    await db.commit()
    start, end = await _events(db, "unpaid")
    assert [d["name"] for d in start.after["debtors"]] == ["P1", "P2", "P3"]
    assert (end.after["received"], end.after["debt"]) == (50_000, 50_000)
    app.dependency_overrides.pop(accounting_user)
    rows = await _read(api, world.maria, area="money", tournament_id=world.t.id)
    assert rows[0]["title"] == "Не оплатили к концу игры: 2 из 4"
    assert rows[0]["details"] == "P2 250 AED, P3 250 AED; собрано 500 AED"


async def test_bot_talk(api, db, club):  # noqa: F811
    p, headers = club.players[0], {"X-Bot-Secret": "bot-secret"}
    r = await api.post("/internal/journal", headers=headers, json={"events": [
        {"direction": "in", "action": "button", "telegram_id": p.telegram_id, "name": "P0",
         "text": "rcpt:cash:X", "label": "Наличными на месте"},
        {"direction": "in", "action": "message", "telegram_id": 42, "name": "Гость", "text": "/start"},
        {"direction": "out", "action": "send", "telegram_id": 42, "chat_id": 42, "text": "<b>Привет</b>"},
    ]})
    assert r.status_code == 200
    rows = await _read(api, club.maria, area="bot")
    assert [(r["title"], r["details"], r["who"]) for r in rows] == [
        ("Бот написал", "Привет", "Бот"),
        ("Написал(а) боту: /start", "Гость", "Гость"),
        ("Кнопка в боте: Наличными на месте", "P0", "P0"),
    ]


async def test_actions_in_the_bot_name_the_player(api, db, club):  # noqa: F811
    p = club.players[0]
    r = await api.post("/internal/leave-from-callback", headers={"X-Bot-Secret": "bot-secret"},
                       json={"telegram_id": p.telegram_id, "tournament_code": club.t.entry_code})
    assert r.status_code == 200, r.text
    [row] = await _events(db, "tournament_participants", action="delete")
    assert (row.source, row.actor_id, row.user_id) == ("bot", p.id, p.id)
    # The message about it is found by the game too, and says whom it was for.
    messages = await _read(api, club.maria, area="bot", tournament_id=club.t.id, service=True)
    assert {"Бот"} == {m["who"] for m in messages if "очередь" in m["title"]}
    [request] = await _events(db, "request")
    assert (request.action, request.request_id) == ("200", row.request_id)


async def test_undelivered_message_shows_why(api, db, club, monkeypatch):  # noqa: F811
    async def blocked(_method, _payload):
        raise RuntimeError("bot was blocked by the user")

    monkeypatch.setattr("app.services.outbox_handlers._telegram_call", blocked)
    db.add(Outbox(kind="telegram.sendMessage", max_attempts=1,
                  payload={"chat_id": club.players[1].telegram_id, "text": "Напоминаем"}))
    await db.commit()
    await process_pending(db)
    await db.commit()
    [row] = await _read(api, club.maria, area="bot")
    assert (row["title"], row["player"], row["source"]) == ("Сообщение бота не дошло", "P1", "автоматически")
    assert "blocked" in row["details"]


async def test_rolled_back_change_leaves_no_trace(db, club):
    maria = club.maria.id
    db.add(TournamentParticipant(tournament_id=club.t.id, user_id=maria, status="confirmed"))
    await db.flush()
    await db.rollback()
    assert not await _events(db, "tournament_participants", user_id=maria)


async def test_sql_typed_on_the_server_is_written_too(engine, db, club):
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE users SET rating = 5 WHERE id = :id"), {"id": club.maria.id})
    row = (await _events(db, "users", user_id=club.maria.id))[-1]
    assert (row.source, row.actor_id, list(row.before), row.after["rating"]) == ("server", None, ["rating"], 5)


async def test_nobody_rewrites_it(engine, club):
    for sql in ("DELETE FROM journal", "UPDATE journal SET actor_id = 1", "TRUNCATE journal"):
        with pytest.raises(DBAPIError, match="append-only"):
            async with engine.begin() as conn:
                await conn.execute(text(sql))


async def test_deleted_player_and_game_keep_their_names(api, db, club):  # noqa: F811
    p = club.players[3]
    await db.delete(await db.scalar(select(TournamentParticipant).filter_by(user_id=p.id)))
    await db.delete(await db.get(User, p.id))
    await db.commit()
    rows = await _read(api, club.maria, area="signups", user_id=p.id)
    assert rows[0]["player"] == "P3 (удалено)"


async def test_pages_do_not_repeat_or_skip(api, club):  # noqa: F811
    everything = [r["id"] for r in await _read(api, club.maria, service=True, limit=200)]
    seen, cursor = [], None
    while True:
        params = {"service": True, "limit": 3, **({"before_id": cursor} if cursor else {})}
        page = (await api.get(J, params=params, headers=_as(club.maria))).json()
        seen += [r["id"] for r in page["rows"]]
        if (cursor := page["next"]) is None:
            break
    assert seen == everything and len(seen) > 6


async def test_file_holds_everything(api, db, club):  # noqa: F811
    club.players[0].first_name = "=cmd()"
    await db.commit()
    r = await api.get(f"{J}/export.csv", headers=_as(club.maria))
    rows = list(csv.DictReader(io.StringIO(r.text.lstrip("\ufeff")), delimiter=";"))
    count = await db.scalar(text("SELECT count(*) FROM journal"))
    assert len(rows) == count
    assert rows[-1]["Что произошло"] == "Выгружен журнал" and rows[-1]["Кто"] == "Мария"
    assert not any(v.startswith("=") for row in rows for v in row.values())
    only = await api.get(f"{J}/export.csv", params={"area": "games"}, headers=_as(club.maria))
    assert {row["Таблица"] for row in csv.DictReader(io.StringIO(only.text.lstrip("\ufeff")), delimiter=";")} == {"tournaments"}


async def test_login_secrets_stay_out(api, db, club):  # noqa: F811
    start = (await api.post(f"{A}/auth/start")).json()
    token = start["url"].split("login_")[1]
    r = await api.post("/internal/web-login/answer", headers={"X-Bot-Secret": "bot-secret"}, json={
        "token": token, "code": start["code"], "telegram_id": club.maria.telegram_id,
    })
    assert r.json() == {"status": "approved"}
    dump = "".join((await db.scalars(text("SELECT coalesce(before::text, '') || coalesce(after::text, '') FROM journal"))).all())
    assert token not in dump
    assert (await _read(api, club.maria))[0]["title"] == "Вход в бухгалтерию"
