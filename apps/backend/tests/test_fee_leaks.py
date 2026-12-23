"""Money must not disappear when players leave, games are cancelled or accounts erased."""

from datetime import date, datetime, timedelta

import pytest
from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.domains.accounting.models import LateLeave
from app.domains.tournaments.timeutil import tournament_tz
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentParticipant, TournamentStatus
from app.models.user import User

from .test_accounting import A, _expense, _fee, api, world  # noqa: F401 — fixtures
from .test_player_balance import _cash, _checkout, _move, no_telegram  # noqa: F401 — fixture


def _as(user):
    user_id = user.id

    async def current(db: AsyncSession = Depends(get_db)):
        return await db.get(User, user_id)

    app.dependency_overrides[get_current_user] = current


async def _starts_in(db, w, hours):
    start = datetime.now(tournament_tz()) + timedelta(hours=hours)
    w.t.status = TournamentStatus.registration
    w.t.date, w.t.start_time = start.date().isoformat(), start.strftime("%H:%M:%S")
    w.t.format_settings = {"participation_price_aed": 250, "refund_deadline_hours": 5}
    await db.commit()


async def _game_day(db, w):
    w.t.date = str(date.today() - timedelta(days=1))
    await db.commit()


async def _leave(api, w, player):  # noqa: F811
    _as(player)
    r = await api.post(f"/tournaments/{w.t.id}/leave")
    assert r.status_code == 200, r.text


async def _last_text(db):
    return (await db.scalars(select(Outbox).order_by(Outbox.id))).all()


async def test_late_leaver_still_owes(api, db, world):  # noqa: F811
    await _starts_in(db, world, 2)
    p = world.players[0]
    await _leave(api, world, p)
    assert any("250 AED остаётся к оплате" in str(m.payload) for m in await _last_text(db))
    await _game_day(db, world)
    d = (await api.get(world.url)).json()
    assert (d["debtors"], d["debt"], d["players"]) == (4, 100_000, 3)
    assert [r["name"] for r in d["roster"] if r.get("left")] == ["P0"]
    assert (await api.get(f"{A}/overview")).json()["debt"] == 100_000
    assert (await api.get(f"{A}/cash")).json()["to_receive"] == 100_000
    assert (await api.post(f"{world.url}/remind")).status_code == 200
    assert sum("поэтому взнос остаётся" in str(m.payload) for m in await _last_text(db)) == 1

    assert (await _fee(api, world, 0)).status_code == 200
    d = (await api.get(world.url)).json()
    assert (d["debtors"], d["fees_received"]) == (3, 25_000)
    assert len([r for r in d["roster"] if r["id"] == p.id]) == 1


async def test_late_debt_can_be_forgiven_and_blocks_closing(api, db, world):  # noqa: F811
    await _starts_in(db, world, 2)
    await _leave(api, world, world.players[0])
    for i in (1, 2, 3):
        await _fee(api, world, i)
    world.t.status = TournamentStatus.completed
    await db.commit()
    assert (await api.post(f"{world.url}/close")).status_code == 409
    assert (await _fee(api, world, 0, amount=0)).status_code == 200
    assert (await api.post(f"{world.url}/close")).status_code == 200


async def test_leaving_in_time_owes_nothing(api, db, world):  # noqa: F811
    await _starts_in(db, world, 30)
    await _leave(api, world, world.players[0])
    await _game_day(db, world)
    assert (await api.get(world.url)).json()["debtors"] == 3
    assert await db.scalar(select(func.count()).select_from(LateLeave)) == 0


async def test_late_cash_fee_stays_with_the_club(api, db, world):  # noqa: F811
    await _starts_in(db, world, 2)
    await _fee(api, world, 0)
    await _leave(api, world, world.players[0])
    assert await _cash(api) == (25_000, 0)
    assert (await api.get(world.url)).json()["fees_received"] == 25_000


@pytest.mark.parametrize("how", ["leave", "kick", "replace", "cancel"])
async def test_cash_fee_goes_to_the_balance(api, db, world, make_user, how):  # noqa: F811
    await _starts_in(db, world, 30)
    await _fee(api, world, 0)
    await _fee(api, world, 1, amount=0)  # nothing to return
    p = world.players[0]
    url = f"/tournaments/{world.t.id}"
    _as(world.maria)
    if how == "leave":
        await _leave(api, world, p)
    elif how == "kick":
        assert (await api.post(f"{url}/participants/{p.id}/kick")).status_code == 200
    elif how == "replace":
        new = await make_user()
        r = await api.post(f"{url}/participants/{p.id}/replace", json={"new_user_id": new.id})
        assert r.status_code == 200
    else:
        assert (await api.post(f"{url}/cancel")).status_code == 200
        assert (await api.post(f"{url}/cancel")).status_code == 400
    assert await _cash(api) == (25_000, 25_000)  # the box holds it, as the player's money
    o = (await api.get(f"{A}/overview")).json()
    assert (o["income"], o["cash"]) == (0, 25_000)
    moves = (await api.get(f"{A}/cash")).json()["moves"]
    assert [(m["kind"], m["amount"]) for m in moves] == [("deposit", 25_000)]


async def test_cancelling_promises_money_only_if_there_was_any(api, db, world):  # noqa: F811
    await _starts_in(db, world, 30)
    _as(world.maria)
    assert (await api.post(f"/tournaments/{world.t.id}/cancel")).status_code == 200
    assert not any("средства возвращены" in str(m.payload) for m in await _last_text(db))


async def test_failed_refund_keeps_the_game(api, db, world, monkeypatch):  # noqa: F811
    await _starts_in(db, world, 30)
    await _fee(api, world, 0)

    async def broken(*_a, **_k):
        raise RuntimeError

    monkeypatch.setattr("app.domains.payments.services.balance.credit_wallet", broken)
    _as(world.maria)
    with pytest.raises(RuntimeError):
        await api.post(f"/tournaments/{world.t.id}/cancel")
    await db.refresh(world.t)
    assert world.t.status == TournamentStatus.registration
    assert await _cash(api) == (25_000, 0)


async def test_wait_list_does_not_bring_a_late_refund(api, db, world, make_user):  # noqa: F811
    await _starts_in(db, world, 2)
    waiting = await make_user()
    db.add(TournamentParticipant(tournament_id=world.t.id, user_id=waiting.id, status="waitlisted"))
    await db.commit()
    p = world.players[0]
    await _move(api, p, 25_000)
    assert (await _checkout(api, world, p)).json()["status"] == "paid_from_wallet"
    await _leave(api, world, p)
    r = await api.post(f"/tournaments/join/{world.t.entry_code}")
    assert r.status_code == 200
    await api.post("/payments/tournament-refund", json={"tournament_id": world.t.id})
    await _leave(api, world, p)
    assert await _cash(api) == (25_000, 0)


async def test_late_leaver_who_came_back_owes_one_fee(api, db, world):  # noqa: F811
    await _starts_in(db, world, 2)
    await _leave(api, world, world.players[0])
    await api.post(f"/tournaments/join/{world.t.entry_code}")
    await _game_day(db, world)
    assert (await api.get(world.url)).json()["debt"] == 100_000


async def test_account_is_not_erased_with_games_or_debts(api, db, world):  # noqa: F811
    await _expense(api, world, 100)  # the club keeps its books here
    _as(world.maria)
    assert (await api.delete("/users/me")).status_code == 409
    assert await db.scalar(select(func.count()).select_from(Tournament)) == 1
    p = world.players[0]
    _as(p)
    assert "взнос" in (await api.delete("/users/me")).json()["detail"]
    await _fee(api, world, 0)
    assert (await api.delete("/users/me")).status_code == 204

    await _starts_in(db, world, 30)
    _as(world.players[1])
    assert "снимитесь" in (await api.delete("/users/me")).json()["detail"]

    await _starts_in(db, world, 2)
    await _leave(api, world, world.players[2])
    assert "взнос" in (await api.delete("/users/me")).json()["detail"]
