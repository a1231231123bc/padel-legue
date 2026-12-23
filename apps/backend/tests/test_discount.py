"""A discount: one player pays their own price for one game, and it adds up everywhere."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.config import settings
from app.dependencies import get_current_user
from app.domains.accounting.auth import accounting_user
from app.domains.accounting.service import load_tournament
from app.domains.journal.unpaid import record_unpaid
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import PlayerPrice, TournamentStatus
from app.services.game_reminder import _remind

from .test_accounting import A, _fee, api, world  # noqa: F811, F401 — fixtures
from .test_receipts import LINK, _page, _send, bot  # noqa: F401 — an autouse fixture

DAY = date.today() + timedelta(days=10)


@pytest.fixture(autouse=True)
def no_telegram(monkeypatch):
    async def _none(*_a, **_k):
        return None

    monkeypatch.setattr("app.domains.payments.routers.payments.edit_tournament_pay_dm_to_paid", _none)


@pytest.fixture
async def upcoming(db, world):  # noqa: F811
    world.t.status = TournamentStatus.registration
    world.t.date = DAY.isoformat()
    world.t.format_settings = {"participation_price_aed": 250, "payment_link": LINK}
    await db.commit()
    return world


async def _price(api, w, i, amount):  # noqa: F811
    return await api.put(f"{w.url}/players/{w.players[i].id}/price", json={"amount": amount})


async def _row(api, w, i):  # noqa: F811
    d = (await api.get(w.url)).json()
    return next(r for r in d["roster"] if r["id"] == w.players[i].id)


async def test_books_agree(api, db, world):  # noqa: F811
    assert (await _price(api, world, 0, 20_000)).status_code == 200
    assert (await _price(api, world, 0, 21_000)).status_code == 200  # changed their mind
    d = (await api.get(world.url)).json()
    assert (d["debt"], d["income"]) == (96_000, 96_000)
    assert (await api.get(f"{A}/overview")).json()["debt"] == 96_000
    assert (await api.get(f"{A}/cash")).json()["to_receive"] == 96_000
    await record_unpaid(db)
    await db.commit()

    fee = (await _fee(api, world, 0)).json()  # «Сдал взнос» takes the own price
    assert fee["amount"] == 21_000
    row = await _row(api, world, 0)
    assert (row["price"], row["due"]) == (21_000, 0)
    for i in (1, 2, 3):
        assert (await _fee(api, world, i)).json()["amount"] == 25_000
    d = (await api.get(world.url)).json()
    assert (d["income"], d["debt"], d["cash"], d["settled"]) == (96_000, 0, 96_000, True)
    assert (await api.post(f"{world.url}/close")).status_code == 200
    assert (await _price(api, world, 0, None)).status_code == 409  # the book is closed

    rows = (await api.get(f"{A}/journal", params={"area": "money"})).json()["rows"]
    titles = [r["title"] for r in rows]
    assert "Скидка на игру" in titles and "Изменена скидка на игру" in titles
    assert any("P0 210 AED" in r["details"] for r in rows)


async def test_what_is_refused(api, world):  # noqa: F811
    for amount in (0, -100, 25_000, 30_000, 12_345):
        assert (await _price(api, world, 0, amount)).status_code in (400, 422), amount
    assert (await api.put(f"{world.url}/players/{world.maria.id}/price", json={"amount": 100})).status_code == 404
    fee = (await _fee(api, world, 0)).json()
    assert (await _price(api, world, 0, 20_000)).status_code == 409
    await api.delete(f"{A}/entries/{fee['id']}")
    # Brought the lower sum before the discount was written down: now it is settled.
    await _fee(api, world, 0, amount=20_000)
    assert (await _row(api, world, 0))["due"] == 5_000
    assert (await _price(api, world, 0, 20_000)).status_code == 200
    assert (await _row(api, world, 0))["due"] == 0
    assert (await _price(api, world, 0, None)).status_code == 200
    assert (await _row(api, world, 0))["due"] == 5_000


async def test_only_admins_give_it(api, world, make_user, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "environment", "development")
    app.dependency_overrides.pop(accounting_user)
    organizer = await make_user(role="organizer", organizer_approved=True)
    for user, code in ((world.players[0], 403), (organizer, 403), (world.maria, 200)):
        r = await api.put(
            f"{world.url}/players/{world.players[0].id}/price", json={"amount": 20_000},
            headers={"X-Init-Data": f"dev:{user.telegram_id}"},
        )
        assert r.status_code == code


async def test_player_sees_and_pays_the_own_price(api, db, upcoming):  # noqa: F811
    p, other = upcoming.players[:2]
    await _price(api, upcoming, 0, 20_000)
    url = f"/tournaments/{upcoming.t.id}"
    app.dependency_overrides[get_current_user] = lambda: other
    seen = await api.get(url)
    assert seen.json()["my_price_aed"] == 250 and "200" not in str(seen.json()["participants"])
    app.dependency_overrides[get_current_user] = lambda: p
    assert (await api.get(url)).json()["my_price_aed"] == 200

    await api.post(f"{A}/balances/{p.id}", json={
        "amount": 22_000, "direction": "in", "request_id": str(uuid4()),
    })
    pay = {"tournament_id": upcoming.t.id}
    assert (await api.post("/payments/tournament-checkout", json={**pay, "amount": 25_000})).status_code == 400
    r = await api.post("/payments/tournament-checkout", json={**pay, "amount": 20_000})
    assert r.json()["status"] == "paid_from_wallet"
    assert (await api.get(f"{A}/balances/{p.id}")).json()["balance"] == 2_000
    assert (await _row(api, upcoming, 0))["due"] == 0


async def test_admin_takes_it_from_the_balance(api, upcoming):  # noqa: F811
    p = upcoming.players[0]
    await _price(api, upcoming, 0, 20_000)
    await api.post(f"{A}/balances/{p.id}", json={
        "amount": 20_000, "direction": "in", "request_id": str(uuid4()),
    })
    assert (await api.post(f"{upcoming.url}/fees/{p.id}/from-balance")).status_code == 200
    assert (await api.get(f"{A}/balances/{p.id}")).json()["balance"] == 0


async def test_receipt_is_checked_against_the_own_price(api, db, upcoming):  # noqa: F811
    await _price(api, upcoming, 0, 20_000)
    r = await _send(api, upcoming.players[0], _page("200.00"))
    assert "Чек принят" in r["text"], r
    row = await _row(api, upcoming, 0)
    assert (row["due"], row["fees"][0]["amount"]) == (0, 20_000)
    r = await _send(api, upcoming.players[1], _page("200.00", time="13:10:00"), sha="b")
    assert "Чек принят" not in r["text"]


async def test_reminder_names_the_own_price(api, db, upcoming):  # noqa: F811
    await _price(api, upcoming, 0, 20_000)
    chats = [p.telegram_id for p in upcoming.players[:2]]
    game_id = upcoming.t.id
    db.expire_all()
    await _remind(db, await load_tournament(db, game_id))
    await db.commit()
    texts = {m.payload["chat_id"]: m.payload["text"] for m in await db.scalars(select(Outbox))}
    mine, theirs = (texts[chat] for chat in chats)
    assert "Взнос 200 AED" in mine and "У вас скидка" in mine
    assert "Взнос 250 AED" in theirs and "скидка" not in theirs


async def test_late_leaver_owes_the_own_price(api, db, upcoming):  # noqa: F811
    upcoming.t.format_settings = {"participation_price_aed": 250, "refund_deadline_hours": 10**5}
    await db.commit()
    await _price(api, upcoming, 0, 20_000)
    app.dependency_overrides[get_current_user] = lambda: upcoming.players[0]
    assert (await api.post(f"/tournaments/{upcoming.t.id}/leave")).status_code == 200
    row = await _row(api, upcoming, 0)
    assert (row["left"], row["due"]) == (True, 20_000)


async def test_game_price_below_the_discount_wins_and_deleting_the_game_works(api, db, upcoming):  # noqa: F811
    await _price(api, upcoming, 0, 20_000)
    upcoming.t.format_settings = {"participation_price_aed": 150}
    await db.commit()
    assert (await _row(api, upcoming, 0))["price"] == 15_000
    app.dependency_overrides[get_current_user] = lambda: upcoming.maria
    assert (await api.delete(f"/tournaments/{upcoming.t.id}")).status_code in (200, 204)
    assert (await db.scalars(select(PlayerPrice))).all() == []
