"""Fees in parts, history of corrections, retries, joined profiles."""

import asyncio
from uuid import uuid4

from sqlalchemy import func, select

from app.domains.accounting.models import AccountingEntry
from app.domains.payments.models.wallet import WalletTransaction
from app.domains.payments.services.wallet_reconcile import find_mismatches
from app.models.outbox import Outbox
from app.models.tournament import TournamentParticipant, TournamentStatus
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate

from .test_accounting import A, _expense, _fee, api, world  # noqa: F401 — fixtures
from .test_fee_leaks import _as, _leave, _starts_in
from .test_player_balance import _cash, _checkout, _move, no_telegram  # noqa: F401 — fixture


async def _row(api, w, i=0):  # noqa: F811
    d = (await api.get(w.url)).json()
    return d, next(r for r in d["roster"] if r["id"] == w.players[i].id)


async def test_fee_in_parts(api, db, world):  # noqa: F811
    assert (await _fee(api, world, 0, amount=10_000)).status_code == 200
    d, row = await _row(api, world)
    assert (d["debt"], d["debtors"], d["fees_received"], row["due"]) == (90_000, 4, 10_000, 15_000)
    assert (await api.post(f"{world.url}/remind")).status_code == 200
    texts = [m.payload["text"] for m in await db.scalars(select(Outbox))]
    assert sum("150 AED" in t for t in texts) == 1 and sum("250 AED" in t for t in texts) == 3
    assert (await _fee(api, world, 0)).json()["amount"] == 15_000  # the rest
    assert (await _fee(api, world, 0)).status_code == 409
    d, row = await _row(api, world)
    assert (d["debt"], d["debtors"], row["due"], len(row["fees"])) == (75_000, 3, 0, 2)


async def test_rest_of_the_fee_can_be_waived(api, world):  # noqa: F811
    await _fee(api, world, 0, amount=10_000)
    assert (await _fee(api, world, 0, amount=0)).status_code == 200
    d, row = await _row(api, world)
    assert (d["debtors"], row["due"], d["fees_received"]) == (3, 0, 10_000)


async def test_rest_is_taken_from_the_balance_and_all_comes_back(api, db, world):  # noqa: F811
    await _starts_in(db, world, 30)
    p = world.players[0]
    await _fee(api, world, 0, amount=10_000)
    await _move(api, p, 20_000)
    r = await _checkout(api, world, p)
    assert (r.status_code, r.json()["status"]) == (200, "paid_from_wallet")
    assert await _cash(api) == (30_000, 5_000)
    assert (await _checkout(api, world, p)).json()["status"] == "already_paid"
    await _leave(api, world, p)
    assert await _cash(api) == (30_000, 30_000)
    assert await find_mismatches(db) == []


async def test_raised_price_leaves_the_difference(api, db, world):  # noqa: F811
    p = world.players[0]
    await _move(api, p, 100_000)
    url = f"{world.url}/fees/{p.id}/from-balance"
    await api.post(url)
    world.t.format_settings = {"participation_price_aed": 300}
    await db.commit()
    assert (await _row(api, world))[1]["due"] == 5_000
    await api.post(url)
    await api.post(url)
    d, row = await _row(api, world)
    assert (row["due"], row["balance"], len(row["fees"])) == (0, 70_000, 2)
    await api.delete(f"{A}/entries/{row['fees'][1]['id']}")
    d, row = await _row(api, world)
    assert (row["due"], row["balance"]) == (5_000, 75_000)


async def test_app_shows_a_cash_fee_as_paid(api, world):  # noqa: F811
    await _fee(api, world, 0)
    await _fee(api, world, 1, amount=10_000)
    await _fee(api, world, 2, amount=0)
    _as(world.players[3])
    d = (await api.get(f"/tournaments/{world.t.id}")).json()
    paid = {p["user"]["id"]: p["paid"] for p in d["participants"]}
    assert [paid[p.id] for p in world.players] == [True, False, True, False]
    assert (await _checkout(api, world, world.players[0])).json()["status"] == "already_paid"


async def test_cancelled_game_takes_no_money(api, db, world):  # noqa: F811
    world.t.status = TournamentStatus.cancelled
    await db.commit()
    p = world.players[0]
    await _move(api, p, 100_000)
    assert (await _checkout(api, world, p)).status_code == 409
    assert (await api.post(f"{world.url}/fees/{p.id}/from-balance")).status_code == 409
    assert (await _fee(api, world, 0)).status_code == 409
    assert await _cash(api) == (100_000, 100_000)


async def test_retry_records_once(api, db, world):  # noqa: F811
    key = str(uuid4())
    body = {"kind": "expense", "title": "Мячи", "category": "balls", "amount": 5_000, "request_id": key}
    done = await asyncio.gather(*(api.post(f"{A}/entries", json=body) for _ in range(5)))
    assert {r.status_code for r in done} == {201}
    assert len({r.json()["id"] for r in done}) == 1
    fee = str(uuid4())
    done = [await _fee(api, world, 0, amount=10_000, request_id=fee) for _ in range(2)]
    assert {r.status_code for r in done} == {200}
    assert await db.scalar(select(func.count(AccountingEntry.id))) == 2


async def test_history_of_corrections(api, world):  # noqa: F811
    e = (await _expense(api, world, 40_000, is_paid=False)).json()
    url = f"{A}/entries/{e['id']}"
    body = {"kind": "expense", "tournament_id": world.t.id, "category": "courts", "title": "Корты",
            "amount": 4_000, "is_paid": False, "occurred_on": e["occurred_on"]}
    await api.put(url, json=body)
    await api.put(url, json=body)  # nothing new: no row
    await api.post(f"{url}/pay")
    await api.delete(url)
    fee = (await _fee(api, world, 0)).json()
    await api.delete(f"{A}/entries/{fee['id']}")
    rows = (await api.get(f"{A}/changes")).json()
    assert [r["action"] for r in rows] == ["delete", "delete", "pay", "edit"]
    assert (rows[3]["before"]["amount"], rows[3]["after"]["amount"]) == (40_000, 4_000)
    assert rows[0]["before"]["title"] == "P0" and rows[0]["after"] is None
    assert {(r["author"], r["tournament_before"]) for r in rows} == {("Мария", "Кубок")}


# ── Players added by hand ────────────────────────────────────────────────────


async def _by_hand(db, w, i, username=None):
    p = await db.get(User, w.players[i].id)
    p.telegram_id, p.username = -100 - i, username
    await db.commit()
    return p


async def _login(db, telegram_id, username=None):
    user, _ = await UserRepository(db).upsert(
        UserCreate(telegram_id=telegram_id, first_name="Из телеграма", username=username))
    await db.commit()
    return user


async def test_linked_by_telegram_id_or_username_opens_the_same_profile(api, db, world):  # noqa: F811
    p = await _by_hand(db, world, 0)
    await _move(api, p, 50_000)
    p.telegram_id = 777_001  # what link-telegram.sql did
    await db.commit()
    assert (await _login(db, 777_001, "nick")).id == p.id

    q = await _by_hand(db, world, 1, username="ivan")
    await _move(api, q, 50_000)
    got = await _login(db, 777_002, "Ivan")
    assert (got.id, got.telegram_id, got.first_name) == (q.id, 777_002, "P1")
    assert (await _login(db, 777_002, "Ivan")).id == q.id
    assert (await _login(db, 777_003, "ivan2")).id not in {p.id, q.id}


async def test_parallel_first_requests_claim_one_profile(db, session_factory, world):  # noqa: F811
    q = await _by_hand(db, world, 1, username="ivan")

    async def first_open():
        async with session_factory() as s:
            return (await _login(s, 777_002, "ivan")).id

    assert set(await asyncio.gather(*(first_open() for _ in range(6)))) == {q.id}


async def test_username_does_not_give_admin_rights(db, world):  # noqa: F811
    q = await _by_hand(db, world, 1, username="boss")
    q.role = "admin"
    await db.commit()
    assert (await _login(db, 777_002, "boss")).id != q.id


async def test_merge_moves_games_and_money(api, db, world):  # noqa: F811
    old = await _by_hand(db, world, 0)
    old_id = old.id
    world.t.champion_user_ids = [world.players[1].id, old_id]
    await db.commit()
    await _fee(api, world, 0, amount=10_000)
    await _move(api, old, 50_000)
    new = await _login(db, 777_001)
    new_id, second_id = new.id, world.players[1].id
    await _move(api, new, 7_000)
    await _move(api, old, 1_000, "out")
    listed = {p["id"]: p["manual"] for p in (await api.get(f"{A}/balances")).json()["players"]}
    assert listed[old_id] and not listed[new.id]
    total = await _cash(api)

    r = await api.post(f"{A}/balances/{old_id}/merge", json={"into_id": new.id})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert await _cash(api) == total
    d = (await api.get(f"{A}/balances/{new_id}")).json()
    assert d["balance"] == 56_000
    assert [m["balance_after"] for m in d["moves"]] == [56_000, 57_000, 50_000]
    assert await find_mismatches(db) == []
    assert await db.scalar(select(func.count()).where(WalletTransaction.user_id == old_id)) == 0
    assert await db.get(User, old_id) is None
    d = (await api.get(world.url)).json()
    assert next(r["due"] for r in d["roster"] if r["id"] == new_id) == 15_000
    await db.refresh(world.t)
    assert world.t.champion_user_ids == [second_id, new_id]
    assert (await api.get(f"{A}/changes")).json()[0]["action"] == "merge"


async def test_merge_is_refused_when_unsafe(api, db, world):  # noqa: F811
    a, b = world.players[0].id, world.players[1].id
    url = f"{A}/balances/{a}/merge"
    assert (await api.post(url, json={"into_id": b})).status_code == 409  # a real profile
    await _by_hand(db, world, 0)
    r = await api.post(url, json={"into_id": b})
    assert r.status_code == 409 and "Кубок" in r.json()["detail"]  # both on the roster
    assert (await api.post(url, json={"into_id": a})).status_code == 409
    assert await db.scalar(select(func.count(TournamentParticipant.id))) == 4
