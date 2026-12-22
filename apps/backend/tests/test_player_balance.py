"""Cash deposits on a player's balance and entry fees taken from it."""

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.dependencies import get_current_user
from app.domains.accounting.models import AccountingEntry
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import TournamentStatus

from .test_accounting import A, _fee, api, world  # noqa: F401 — fixtures


@pytest.fixture(autouse=True)
def no_telegram(monkeypatch):
    async def _none(*_a, **_k):
        return None

    monkeypatch.setattr("app.domains.payments.routers.payments.edit_tournament_pay_dm_to_paid", _none)


async def _move(api, player, amount, direction="in", request_id=None):  # noqa: F811
    return await api.post(f"{A}/balances/{player.id}", json={
        "amount": amount, "direction": direction, "request_id": request_id or str(uuid4()),
    })


async def _cash(api):  # noqa: F811
    d = (await api.get(f"{A}/cash")).json()
    return d["total"], d["on_balances"]


async def _checkout(api, w, player, amount=25_000):  # noqa: F811
    app.dependency_overrides[get_current_user] = lambda: player
    return await api.post("/payments/tournament-checkout", json={
        "tournament_id": w.t.id, "amount": amount,
    })


async def _upcoming(db, w):
    w.t.status = TournamentStatus.registration
    w.t.date = "2099-01-01"
    await db.commit()


async def test_deposit_is_cash_but_not_income(api, db, world):  # noqa: F811
    p = world.players[0]
    r = await _move(api, p, 100_000)
    assert r.json() == {"balance": 100_000}
    assert await _cash(api) == (100_000, 100_000)
    o = (await api.get(f"{A}/overview")).json()
    assert (o["other_income"], o["cash"]) == (0, 100_000)
    messages = (await db.scalars(select(Outbox))).all()
    assert "1000 AED" in messages[-1].payload["text"]

    assert (await _move(api, p, 100_001, "out")).status_code == 409
    assert (await _move(api, p, 40_000, "out")).json() == {"balance": 60_000}
    assert await _cash(api) == (60_000, 60_000)
    d = (await api.get(f"{A}/balances/{p.id}")).json()
    assert [m["amount"] for m in d["moves"]] == [-40_000, 100_000]
    rows = (await api.get(f"{A}/balances")).json()
    assert rows["total"] == 60_000
    assert rows["players"][0]["id"] == p.id
    assert "Пополнение баланса" in (await api.get(f"{A}/export.csv")).text


async def test_double_tap_tops_up_once(api, world):  # noqa: F811
    key = str(uuid4())
    done = await asyncio.gather(*(_move(api, world.players[0], 100_000, request_id=key) for _ in range(5)))
    assert {r.status_code for r in done} == {200}
    assert await _cash(api) == (100_000, 100_000)


async def test_admin_takes_fee_from_balance_and_undoes_it(api, world):  # noqa: F811
    p = world.players[0]
    url = f"{world.url}/fees/{p.id}/from-balance"
    assert (await api.post(url)).status_code == 409  # empty balance
    await _move(api, p, 100_000)
    assert (await api.post(url)).status_code == 200
    await api.post(url)  # twice: nothing more is taken
    assert await _cash(api) == (100_000, 75_000)
    d = (await api.get(world.url)).json()
    assert (d["fees_received"], d["debtors"], d["cash"]) == (25_000, 3, 0)
    fee = next(r["fees"][0] for r in d["roster"] if r["id"] == p.id)
    assert fee["from_balance"]
    assert (await _fee(api, world, 0)).status_code == 409  # not in cash too

    assert (await api.delete(f"{A}/entries/{fee['id']}")).status_code == 200
    assert await _cash(api) == (100_000, 100_000)
    assert (await api.get(world.url)).json()["debtors"] == 4


async def test_deposits_are_not_edited_in_the_journal(api, db, world):  # noqa: F811
    await _move(api, world.players[0], 100_000)
    entry = await db.scalar(select(AccountingEntry))
    assert (await api.delete(f"{A}/entries/{entry.id}")).status_code == 409
    body = {"kind": "income", "title": "x", "amount": 1}
    assert (await api.put(f"{A}/entries/{entry.id}", json=body)).status_code == 409


async def test_player_pays_and_leaves(api, db, world):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    await _move(api, p, 60_000)
    assert (await _checkout(api, world, p, 100)).status_code == 400  # wrong price
    done = await asyncio.gather(*(_checkout(api, world, p) for _ in range(4)))
    assert sorted(r.json()["status"] for r in done) == ["already_paid"] * 3 + ["paid_from_wallet"]
    assert await _cash(api) == (60_000, 35_000)
    assert (await api.post(f"/tournaments/{world.t.id}/leave")).status_code == 200
    assert await _cash(api) == (60_000, 60_000)
    assert (await api.get(world.url)).json()["fees_received"] == 0
    assert (await _checkout(api, world, p)).status_code == 409  # no place, no charge


async def test_cash_fee_is_not_charged_again(api, db, world):  # noqa: F811
    await _upcoming(db, world)
    await _move(api, world.players[0], 60_000)
    await _fee(api, world, 0)
    assert (await _checkout(api, world, world.players[0])).json()["status"] == "already_paid"
    assert await _cash(api) == (85_000, 60_000)


@pytest.mark.parametrize("how", ["kick", "cancel", "delete"])
async def test_organizer_returns_the_fee(api, db, world, how):  # noqa: F811
    await _upcoming(db, world)
    world.t.format_settings = {"participation_price_aed": 250, "refund_deadline_hours": 10**6}
    await db.commit()
    p = world.players[0]
    await _move(api, p, 25_000)
    assert (await _checkout(api, world, p)).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: world.maria
    url = f"/tournaments/{world.t.id}"
    if how == "kick":
        r = await api.post(f"{url}/participants/{p.id}/kick")
    elif how == "cancel":
        r = await api.post(f"{url}/cancel")
    else:
        r = await api.delete(url)
    assert r.status_code in (200, 204), r.text
    assert await _cash(api) == (25_000, 25_000)


async def test_admin_dashboards_show_balances(api, world):  # noqa: F811
    p = world.players[0]
    await _move(api, p, 100_000)
    app.dependency_overrides[get_current_user] = lambda: world.maria
    d = (await api.get("/admin/dashboard")).json()["payments"]
    assert (d["wallets_total"], d["wallets_balance_sum"], d["wallets_nonzero"]) == (1, 100_000, 1)
    assert (await api.get(f"/admin/users/{p.id}/dashboard")).json()["wallet"]["balance"] == 100_000


async def test_account_with_money_is_not_deleted(api, world):  # noqa: F811
    p = world.players[0]
    await _move(api, p, 100)
    app.dependency_overrides[get_current_user] = lambda: p
    assert (await api.delete("/users/me")).status_code == 409
