"""Card payments through Ziina: nobody gets a place or a balance they did not pay for."""

import asyncio
import hashlib
import hmac
import json

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings, settings
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.services import ziina
from app.domains.payments.services.wallet import get_balance
from app.models.notification import Notification
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)

from .test_accounting import A, _fee, api, world  # noqa: F401 — fixtures
from .test_fee_leaks import _as, _leave, _starts_in
from .test_player_balance import _move, _upcoming

PRICE = 25_000


class FakeZiina:
    def __init__(self, prefix="int"):
        self.prefix = prefix
        self.intents, self.refunds, self.refund_status = {}, {}, "completed"

    async def create_payment_intent(self, *, amount, currency, **_):
        await asyncio.sleep(0.02)
        i = f"{self.prefix}-{len(self.intents)}"
        self.intents[i] = {
            "id": i, "amount": amount, "currency_code": currency,
            "status": "requires_payment_instrument", "redirect_url": f"https://pay.ziina.com/{i}",
        }
        return self.intents[i]

    async def get_payment_intent(self, i):
        return dict(self.intents[i])

    async def create_refund(self, refund_id, intent_id, amount, currency):
        self.refunds[refund_id] = {
            "id": refund_id, "payment_intent_id": intent_id, "amount": amount,
            "currency_code": currency, "status": self.refund_status,
        }
        return self.refunds[refund_id]

    async def get_refund(self, refund_id):
        return self.refunds[refund_id]


@pytest.fixture(autouse=True)
def z(monkeypatch):
    fake = FakeZiina()
    fake.second = FakeZiina("two")

    async def _none(*_a, **_k):
        return None

    for module in ("routers.payments", "services.card_payment"):
        monkeypatch.setattr(f"app.domains.payments.{module}.client_for", {1: fake, 2: fake.second}.get)
        monkeypatch.setattr(f"app.domains.payments.{module}.edit_tournament_pay_dm_to_paid", _none)
    monkeypatch.setattr(settings, "ziina_webhook_secret", "s")
    monkeypatch.setattr(settings, "ziina_api_key", "k")
    monkeypatch.setattr(settings, "ziina_title", "Ziina A")
    monkeypatch.setattr(settings, "ziina_2_api_key", "k2")
    monkeypatch.setattr(settings, "ziina_2_webhook_secret", "s2")
    monkeypatch.setattr(settings, "ziina_2_title", "Ziina B")
    return fake


async def _hook(api, data, event="payment_intent.status.updated", secret=b"s", to="", **headers):  # noqa: F811
    body = json.dumps({"event": event, "data": data}).encode()
    sign = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return await api.post(
        f"/payments/webhook{to}", content=body, headers={"X-Hmac-Signature": sign, **headers}
    )


async def _paid(api, z, i="int-0"):  # noqa: F811
    z.intents[i]["status"] = "completed"
    return await _hook(api, z.intents[i])


async def _checkout(api, t, player, amount=PRICE, **extra):  # noqa: F811
    _as(player)
    return await api.post(
        "/payments/tournament-checkout", json={"tournament_id": t.id, "amount": amount, **extra}
    )


async def _balance(session_factory, player):
    async with session_factory() as s:
        return await get_balance(s, player.id)


async def _cash(api):  # noqa: F811
    return (await api.get(f"{A}/cash")).json()


async def _choose(db, t, account):
    t.format_settings = {**t.format_settings, "ziina_account": account}
    await db.commit()


async def _status(session_factory, payment_id):
    async with session_factory() as s:
        return (await s.get(Payment, payment_id)).status


async def test_pays_in_dirhams_whatever_the_app_asks(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    r = await _checkout(api, world.t, p, currency="INR")
    assert r.json()["status"] == "ok"
    assert (z.intents["int-0"]["amount"], z.intents["int-0"]["currency_code"]) == (PRICE, "AED")
    assert (await _paid(api, z)).json()["payment_status"] == "completed"
    assert (await _checkout(api, world.t, p)).json()["status"] == "already_paid"
    await _leave(api, world, p)
    assert await _balance(session_factory, p) == PRICE


@pytest.mark.parametrize("wrong", [{"amount": 200}, {"currency_code": "INR"}])
async def test_other_amount_or_currency_is_not_counted(api, db, world, z, session_factory, wrong):  # noqa: F811
    await _upcoming(db, world)
    r = await _checkout(api, world.t, world.players[0])
    z.intents["int-0"].update(wrong)
    await _paid(api, z)
    assert await _status(session_factory, r.json()["payment_id"]) == PaymentStatus.created


async def test_event_is_not_trusted(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    r = await _checkout(api, world.t, world.players[0])
    lie = {**z.intents["int-0"], "status": "completed"}
    assert (await _hook(api, lie, secret=b"guess")).status_code == 401
    assert (await _hook(api, lie)).status_code == 200  # Ziina itself says it is not paid
    assert await _status(session_factory, r.json()["payment_id"]) == PaymentStatus.requires_payment


async def test_free_game_takes_no_money(api, db, world, z):  # noqa: F811
    await _upcoming(db, world)
    world.t.format_settings = {}
    await db.commit()
    assert (await _checkout(api, world.t, world.players[0], 1_000_000)).status_code == 409
    assert not z.intents


async def test_only_players_of_the_game_pay(api, db, world, z, make_user):  # noqa: F811
    await _upcoming(db, world)
    assert (await _checkout(api, world.t, await make_user())).status_code == 409
    assert not z.intents


async def test_balance_spent_elsewhere_is_not_doubled(api, db, world, z, session_factory):  # noqa: F811
    """200 on the balance + 50 by card; the 200 go to another game before the card is charged."""
    await _upcoming(db, world)
    p = world.players[0]
    await _move(api, p, 20_000)
    other = Tournament(
        title="B", organizer_id=world.maria.id, format=TournamentFormat.americano,
        status=TournamentStatus.registration, date="2099-01-02", start_time="18:00:00",
        format_settings={"participation_price_aed": 200}, max_participants=4,
    )
    db.add(other)
    await db.flush()
    db.add(TournamentParticipant(tournament_id=other.id, user_id=p.id, status="confirmed"))
    await db.commit()
    first = (await _checkout(api, world.t, p)).json()
    assert z.intents["int-0"]["amount"] == 5_000
    assert (await _checkout(api, other, p, 20_000)).json()["status"] == "paid_from_wallet"

    z.intents["int-0"]["status"] = "completed"  # the webhook is lost
    again = (await _checkout(api, world.t, p)).json()
    assert again["status"] == "ok"  # still to pay: the 50 are on the balance now
    assert z.intents["int-1"]["amount"] == 20_000
    assert await _status(session_factory, first["payment_id"]) == PaymentStatus.refunded
    assert await _balance(session_factory, p) == 5_000
    note = await db.scalar(select(Notification).where(Notification.type == "payment_to_balance"))
    assert note.user_id == p.id and note.body.startswith("50 AED")


async def test_missed_webhook_takes_the_balance_part(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    await _move(api, p, 20_000)
    await _checkout(api, world.t, p)
    z.intents["int-0"]["status"] = "completed"
    assert (await _checkout(api, world.t, p)).json()["status"] == "already_paid"
    assert await _balance(session_factory, p) == 0


async def test_poll_and_webhook_together_charge_once(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    await _move(api, p, 10_000)
    payment_id = (await _checkout(api, world.t, p)).json()["payment_id"]
    await _move(api, p, 10_000)
    z.intents["int-0"]["status"] = "completed"
    ask = z.get_payment_intent
    everybody_asked = asyncio.Barrier(3)

    async def slow(i):
        await everybody_asked.wait()
        return await ask(i)

    z.get_payment_intent = slow
    done = await asyncio.gather(
        api.get(f"/payments/{payment_id}/status"),
        _hook(api, z.intents["int-0"]), _hook(api, z.intents["int-0"]),
    )
    assert [r.status_code for r in done] == [200] * 3
    assert await _balance(session_factory, p) == 10_000


async def test_double_tap_makes_one_invoice(api, db, world, z):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    done = await asyncio.gather(*(_checkout(api, world.t, p) for _ in range(4)))
    assert {r.json()["payment_id"] for r in done} == {done[0].json()["payment_id"]}
    assert len(z.intents) == 1


@pytest.mark.parametrize("how", ["left", "cancelled", "cash"])
async def test_late_card_money_goes_to_the_balance(api, db, world, z, session_factory, how):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    payment_id = (await _checkout(api, world.t, p)).json()["payment_id"]
    if how == "left":
        await _leave(api, world, p)
    elif how == "cash":
        assert (await _fee(api, world, 0)).status_code == 200
    else:
        world.t.status = TournamentStatus.cancelled
        await db.commit()
    for _ in range(2):  # an event sent twice
        assert (await _paid(api, z)).status_code == 200
    assert await _status(session_factory, payment_id) == PaymentStatus.refunded
    assert await _balance(session_factory, p) == PRICE


async def test_late_leaver_pays_the_debt_by_card(api, db, world, z, session_factory):  # noqa: F811
    await _starts_in(db, world, 2)
    p = world.players[0]
    payment_id = (await _checkout(api, world.t, p)).json()["payment_id"]
    await _leave(api, world, p)
    await _paid(api, z)
    assert await _status(session_factory, payment_id) == PaymentStatus.completed
    assert await _balance(session_factory, p) == 0


async def test_paying_accepts_the_offered_place(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    mine = (
        TournamentParticipant.tournament_id == world.t.id, TournamentParticipant.user_id == p.id
    )
    place = await db.scalar(select(TournamentParticipant).where(*mine))
    place.status = ParticipantStatus.invited.value
    await db.commit()
    await _checkout(api, world.t, p)
    await _paid(api, z)
    async with session_factory() as s:
        assert await s.scalar(select(TournamentParticipant.status).where(*mine)) == "confirmed"


async def test_refund_returns_what_the_card_paid(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    await _move(api, p, 20_000)
    payment_id = (await _checkout(api, world.t, p)).json()["payment_id"]
    await _paid(api, z)
    _as(world.maria)
    z.refund_status = "failed"
    assert (await api.post("/payments/refund", json={"payment_id": payment_id})).status_code == 502
    assert await _status(session_factory, payment_id) == PaymentStatus.completed
    z.refund_status = "pending"
    r = await api.post("/payments/refund", json={"payment_id": payment_id})
    assert (r.json()["amount"], r.json()["status"]) == (5_000, "pending")
    assert len(z.refunds) == 1  # the same id both times
    assert await _balance(session_factory, p) == 20_000

    refund = next(iter(z.refunds.values()))
    refund["status"] = "failed"
    await _hook(api, refund, event="refund.status.updated")
    async with session_factory() as s:
        assert (await s.get(Payment, payment_id)).ziina_raw_status == "refund_failed"
    # Declined: the 50 are still on the club's Ziina, now as the player's money.
    assert await _balance(session_factory, p) == 25_000
    assert (await _cash(api))["ziina"][0]["total"] == 5_000


async def test_webhook_senders(api, db, world, z, monkeypatch):  # noqa: F811
    await _upcoming(db, world)
    await _checkout(api, world.t, world.players[0])
    monkeypatch.setattr(settings, "environment", "production")
    data = z.intents["int-0"]
    for forwarded, code in (
        ("13.202.161.181", 200), ("6.6.6.6, 3.29.184.186", 200), ("3.29.184.186, 6.6.6.6", 403),
    ):
        assert (await _hook(api, data, **{"X-Forwarded-For": forwarded})).status_code == code


async def test_ziina_down_asks_for_a_retry(api, db, world, z):  # noqa: F811
    await _upcoming(db, world)
    await _checkout(api, world.t, world.players[0])

    async def down(_):
        raise ziina.ZiinaError("down")

    z.get_payment_intent = down
    assert (await _hook(api, z.intents["int-0"])).status_code == 502


async def test_booking_payment_is_private(api, db, world, make_user):  # noqa: F811
    db.add(Payment(booking_id=77, ziina_intent_id="bk", amount=1, status=PaymentStatus.completed))
    await db.commit()
    payment_id = await db.scalar(select(Payment.id).where(Payment.ziina_intent_id == "bk"))
    _as(await make_user())
    assert (await api.get(f"/payments/{payment_id}/status")).status_code == 403


async def test_test_checkout_is_for_admins(api, world):  # noqa: F811
    _as(world.players[0])
    assert (await api.post("/payments/test-checkout", json={})).status_code == 403


@pytest.mark.parametrize(("env", "secret", "test_mode", "ready"), [
    ("production", "s", True, False),
    ("production", "", False, False),
    ("production", "s", False, True),
    ("development", "", True, True),
])
def test_live_server_needs_the_full_setup(env, secret, test_mode, ready):
    s = Settings(
        _env_file=None, environment=env, ziina_api_key="k",
        ziina_webhook_secret=secret, ziina_test_mode=test_mode,
    )
    assert s.card_payments_ready is ready


async def test_client_sends_what_ziina_requires(monkeypatch):
    sent = []

    def answer(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "x", "status": "completed"})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        ziina.httpx, "AsyncClient",
        lambda **_: real(transport=httpx.MockTransport(answer)),
    )
    client = ziina.ZiinaClient("k")
    client.test_mode = False
    await client.create_refund("uuid", "int", 5, "AED")
    assert sent == [
        {"id": "uuid", "payment_intent_id": "int", "amount": 5, "currency_code": "AED"}
    ]


async def test_game_is_paid_to_the_chosen_account(api, db, world, z, session_factory):  # noqa: F811
    await _upcoming(db, world)
    await _choose(db, world.t, 2)
    p = world.players[0]
    payment_id = (await _checkout(api, world.t, p)).json()["payment_id"]
    assert not z.intents and len(z.second.intents) == 1
    # The admin changes their mind: the invoice already given out still counts.
    await _choose(db, world.t, 1)
    paid = z.second.intents["two-0"]
    paid["status"] = "completed"
    # An event of one account can't touch the payments of the other.
    assert (await _hook(api, paid)).status_code == 404
    assert (await _hook(api, paid, to="/2")).status_code == 401  # signed with the first secret
    assert (await _hook(api, paid, to="/2", secret=b"s2")).status_code == 200
    assert (await _hook(api, paid, to="/3")).status_code == 404
    assert await _status(session_factory, payment_id) == PaymentStatus.completed


async def test_new_account_makes_a_new_invoice(api, db, world, z):  # noqa: F811
    await _upcoming(db, world)
    first = (await _checkout(api, world.t, world.players[0])).json()["payment_id"]
    await _choose(db, world.t, 2)
    assert (await _checkout(api, world.t, world.players[0])).json()["payment_id"] != first
    assert (len(z.intents), len(z.second.intents)) == (1, 1)


async def test_missing_account_is_not_replaced(api, db, world, z, monkeypatch):  # noqa: F811
    await _upcoming(db, world)
    await _choose(db, world.t, 2)
    monkeypatch.setattr(settings, "ziina_2_api_key", "")
    assert (await _checkout(api, world.t, world.players[0])).status_code == 503
    assert not z.intents


async def test_admin_sees_accounts_without_keys(api, world, make_user):  # noqa: F811
    _as(world.maria)
    r = await api.get("/payments/accounts")
    assert r.json() == [{"no": 1, "title": "Ziina A"}, {"no": 2, "title": "Ziina B"}]
    _as(world.players[0])
    assert (await api.get("/payments/accounts")).status_code == 403


async def test_books_tell_cash_from_each_ziina(api, db, world, z, session_factory):  # noqa: F811
    """200 in cash on the balance, the last 50 of the fee by card to the second account."""
    await _upcoming(db, world)
    await _choose(db, world.t, 2)
    p = world.players[0]
    await _move(api, p, 20_000)
    await _checkout(api, world.t, p)
    z.second.intents["two-0"]["status"] = "completed"
    await _hook(api, z.second.intents["two-0"], to="/2", secret=b"s2")

    def on_ziina(d):
        return {a["title"]: a["total"] for a in d["ziina"]}

    cash = await _cash(api)
    assert (cash["total"], cash["on_balances"]) == (20_000, 0)
    assert on_ziina(cash) == {"Ziina A": 0, "Ziina B": 5_000}
    game = (await api.get(world.url)).json()
    fees = next(row for row in game["roster"] if row["id"] == p.id)["fees"]
    assert sorted((f["amount"], f["ziina"]) for f in fees) == [
        (5_000, "Ziina B"), (20_000, None)
    ]
    assert game["fees_received"] == PRICE
    assert "Взнос, Ziina B" in (await api.get(f"{A}/export.csv")).text

    # Taking the fee back returns the whole payment; the 50 stay on Ziina as the player's own.
    card_fee = next(f["id"] for f in fees if f["ziina"])
    assert (await api.delete(f"{A}/entries/{card_fee}")).status_code == 200
    cash = await _cash(api)
    assert (cash["total"], cash["on_balances"]) == (20_000, PRICE)
    assert on_ziina(cash)["Ziina B"] == 5_000
    assert await _balance(session_factory, p) == PRICE
    assert not next(
        row for row in (await api.get(world.url)).json()["roster"] if row["id"] == p.id
    )["fees"]


async def test_raised_price_leaves_the_difference(api, db, world, z):  # noqa: F811
    await _upcoming(db, world)
    p = world.players[0]
    await _checkout(api, world.t, p)
    await _paid(api, z)
    world.t.format_settings = {**world.t.format_settings, "participation_price_aed": 300}
    await db.commit()
    assert (await _checkout(api, world.t, p, 30_000)).json()["status"] == "ok"
    assert z.intents["int-1"]["amount"] == 5_000


def test_choice_is_saved_with_the_game():
    from app.repositories.tournament import TournamentRepository
    keep = TournamentRepository(None)._normalize_format_settings
    raw = {"participation_price_aed": 100, "ziina_account": 2}
    for fmt in (TournamentFormat.americano, TournamentFormat.round_robin):
        assert keep(fmt, raw)["ziina_account"] == 2
