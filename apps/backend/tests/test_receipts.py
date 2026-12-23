"""Paying by the club's link: receipts sent to the bot and «Я оплатил»."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.config import settings
from app.domains.accounting.service import today
from app.domains.payments.accounts import game_account
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.receipt import PaymentReceipt
from app.domains.payments.receipt_text import read_receipt, same_name
from app.domains.payments.services.balance import return_all_fees
from app.domains.payments.services.wallet import get_balance
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentParticipant, TournamentStatus

from .test_accounting import A, api, world  # noqa: F401 — fixtures
from .test_fee_leaks import _as

LINK = "https://pay.ziina.com/club"
NOW = date(2026, 12, 23)

ZIINA_PAGE = """x pay.ziina.com
Paid to {payee}
Amount {cur} {amount}
Fee AED 4.70
Total paid AED 254.70
Date & Time {day}, {time}
"""


def _page(amount="250.00", cur="AED", day=None, time="12:59:54", payee="Club Owner"):
    day = (day or today()).strftime("%d.%m.%Y")
    return ZIINA_PAGE.format(amount=amount, cur=cur, day=day, time=time, payee=payee)


# ── Reading ──────────────────────────────────────────────────


def test_ziina_page_is_read():
    r = read_receipt(_page(day=date(2026, 12, 22)), NOW)
    assert r.amounts == {"AED": [25_000]}  # not the fee and not the total
    assert date(2026, 12, 22) in r.dates
    assert (r.payee, r.not_paid, r.references) == ("Club Owner", None, ["T22122026125954"])


@pytest.mark.parametrize(("text", "code", "value"), [
    ("AED 1,250.00", "AED", 125_000),
    ("1 250,50 AED", "AED", 125_050),
    ("Dhs 250", "AED", 25_000),
    ("250 дирхамов", "AED", 25_000),
    ("₹250.00", "INR", 25_000),
    ("INR 250", "INR", 25_000),
    ("$68.07", "USD", 6_807),
    ("250 ₽", "RUB", 25_000),
    ("- AED 250.00", "AED", 25_000),
])
def test_amounts(text, code, value):
    assert read_receipt(text, NOW).amounts == {code: [value]}


@pytest.mark.parametrize("text", [
    "Available balance AED 250.00", "Order 250", "AED 2500", "AED 250.505", "Paused 250",
])
def test_not_an_amount(text):
    assert 25_000 not in read_receipt(text, NOW).amounts.get("AED", [])


@pytest.mark.parametrize("text", [
    "23 Dec 2026, 14:05", "Dec 23, 2026", "December 23 at 14:05", "23 декабря 2026", "23 дек. 14:05",
    "2026-12-23", "23/12/2026", "23.12.26", "12/23/2026", "Wed, 23 Dec",
])
def test_dates(text):
    assert read_receipt(text, NOW).dates == [NOW]


def test_day_without_a_year_is_never_in_the_future():
    assert read_receipt("30 Dec", NOW).dates == [date(2025, 12, 30)]
    assert read_receipt("Market 23, 31/31/2026", NOW).dates == []


@pytest.mark.parametrize("text", [
    "Payment failed", "DECLINED", "Transaction pending", "Платёж не прошёл", "Операция отклонена",
])
def test_not_paid(text):
    assert read_receipt(text, NOW).not_paid


def test_names():
    assert same_name("Elena Ekzamplova", "Elena  Ekzamplova.")
    assert same_name("Elena Ekzamplova", "Elena Ekzamplowa")
    assert not same_name("Elena Ekzamplova", "Ivan Petrov")


# ── Sending ──────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def bot(monkeypatch):
    edited = []

    async def _edit(_db, **kwargs):
        edited.append(kwargs)

    monkeypatch.setattr("app.routers.internal.edit_tournament_pay_dm_to_paid", _edit)
    for name, value in {
        "bot_secret": "b", "ziina_api_key": "", "ziina_2_api_key": "", "community_chat_shared": True,
        "ziina_title": "Ziina A", "ziina_link": LINK, "ziina_payee": "Club Owner",
        "ziina_2_title": "Ziina B", "ziina_2_link": LINK + "2", "ziina_2_payee": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return edited


async def _bot(api, path, user, **body):  # noqa: F811
    return await api.post(
        f"/internal/receipts{path}", headers={"X-Bot-Secret": "b"},
        json={"telegram_id": user.telegram_id, **body},
    )


async def _send(api, user, text, sha="a"):  # noqa: F811
    r = await _bot(api, "", user, file_id=f"f{sha}", file_kind="photo", sha256=sha * 64, text=text)
    assert r.status_code == 200, r.text
    return r.json()


async def _receipts(db):
    query = select(PaymentReceipt).order_by(PaymentReceipt.id)
    return list((await db.scalars(query.execution_options(populate_existing=True))).all())


async def _to(db, user, kind=None):
    rows = (await db.scalars(select(Outbox).order_by(Outbox.id))).all()
    return [r.payload for r in rows if r.payload["chat_id"] == user.telegram_id and kind in (None, r.kind)]


async def _book(api, w):  # noqa: F811
    return (await api.get(w.url)).json()


async def test_right_receipt_pays_the_fee(api, world, db, bot):  # noqa: F811
    p = world.players[0]
    answer = await _send(api, p, _page())
    assert "принят" in answer["text"]
    (receipt,) = await _receipts(db)
    assert (receipt.status, receipt.problems, receipt.decided_by_id) == ("accepted", [], None)
    book = await _book(api, world)
    assert book["fees_received"] == 25_000
    (fee,) = next(r for r in book["roster"] if r["id"] == p.id)["fees"]
    assert fee["ziina"] == "Ziina A"
    cash = (await api.get(f"{A}/cash")).json()
    assert cash["total"] == 0 and cash["ziina"][0]["total"] == 25_000
    assert bot == [{"user_id": p.id, "tournament_id": world.t.id, "or_send": False}]
    (photo,) = await _to(db, world.maria, "telegram.sendFile")
    assert photo["file_id"] == "fa" and photo["silent"]
    assert photo["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"rcpt:undo:{receipt.id}"


@pytest.mark.parametrize(("page", "problem"), [
    (dict(amount="100.00"), "на чеке 100 AED, а нужно 250 AED"),
    (dict(cur="INR"), "валюта INR вместо AED"),
    (dict(cur="?"), "сумма верная, валюта не читается"),
    (dict(payee="Ivan Petrov"), "получатель «Ivan Petrov»"),
    (dict(day=today() - timedelta(days=10)), "дата на чеке"),
])
async def test_wrong_receipt_goes_to_an_admin(api, world, db, page, problem):  # noqa: F811
    answer = await _send(api, world.players[0], _page(**page))
    assert problem in answer["text"]
    (receipt,) = await _receipts(db)
    assert receipt.status == "review" and len(receipt.problems) == 1
    assert (await _book(api, world))["fees_received"] == 0
    (photo,) = await _to(db, world.maria, "telegram.sendFile")
    assert problem in photo["caption"] and not photo["silent"]


async def test_unreadable_receipt_goes_to_an_admin(api, world, db):  # noqa: F811
    await _send(api, world.players[0], "")
    (receipt,) = await _receipts(db)
    assert receipt.problems == ["сумма не читается", "дата не читается", "не видно, кому заплатили"]


async def test_one_receipt_does_not_pay_for_two(api, world, db):  # noqa: F811
    await _send(api, world.players[0], _page(), "a")
    # The same file, and another picture of the same payment.
    assert "уже присылали: P0" in (await _send(api, world.players[1], _page(time="10:00:00"), "a"))["text"]
    assert "уже присылали" in (await _send(api, world.players[2], _page(), "c"))["text"]
    # Another payment of the same day is fine.
    assert "принят" in (await _send(api, world.players[3], _page(time="13:00:01"), "d"))["text"]


async def test_paid_player_has_nothing_to_send(api, world, db):  # noqa: F811
    await _send(api, world.players[0], _page())
    assert "нет игр" in (await _send(api, world.players[0], _page(time="13:00:00"), "b"))["text"]
    assert len(await _receipts(db)) == 1


async def test_same_receipt_twice_while_it_is_checked(api, world, db):  # noqa: F811
    await _send(api, world.players[0], _page(amount="100.00"))
    assert "уже у организатора" in (await _send(api, world.players[0], _page(amount="100.00")))["text"]
    assert len(await _receipts(db)) == 1


async def test_admin_accepts(api, world, db, bot):  # noqa: F811
    p = world.players[0]
    await _send(api, p, "")
    (receipt,) = await _receipts(db)
    # A player can't decide, not even about their own receipt.
    assert (await _bot(api, "/decide", p, receipt_id=receipt.id, action="accept")).status_code == 409
    r = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="accept")
    assert "Мария" in r.json()["text"]
    assert (await _book(api, world))["fees_received"] == 25_000 and bot
    assert "подтверждена" in (await _to(db, p))[-1]["text"]
    again = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="reject")
    assert again.status_code == 409 and "уже принят" in again.json()["detail"]


async def test_admin_rejects_and_the_player_tries_again(api, world, db):  # noqa: F811
    p = world.players[0]
    await _send(api, p, _page(amount="100.00"))
    (receipt,) = await _receipts(db)
    r = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="reject")
    assert r.status_code == 200
    assert "не подтвердил" in (await _to(db, p))[-1]["text"]
    assert "принят" in (await _send(api, p, _page(time="15:00:00"), "b"))["text"]


async def test_admin_undoes_a_forged_receipt(api, world, db, session_factory):  # noqa: F811
    p = world.players[0]
    await _send(api, p, _page())
    (receipt,) = await _receipts(db)
    r = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="undo")
    assert r.status_code == 200, r.text
    book = await _book(api, world)
    assert (book["fees_received"], book["debtors"]) == (0, 4)
    async with session_factory() as s:
        assert await get_balance(s, p.id) == 0  # the money never came
        assert (await s.scalar(select(Payment))).status == PaymentStatus.cancelled
    assert (await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="undo")).status_code == 409


async def test_player_picks_the_game(api, world, db):  # noqa: F811
    p = world.players[0]
    other = Tournament(
        title="Вторая", organizer_id=world.maria.id, format=world.t.format,
        status=TournamentStatus.registration, date=str(date.today() + timedelta(days=1)),
        start_time="18:00:00", max_participants=4,
        format_settings={"participation_price_aed": 250, "ziina_account": 2},
    )
    db.add(other)
    await db.flush()
    db.add(TournamentParticipant(tournament_id=other.id, user_id=p.id, status="confirmed"))
    await db.commit()
    other_id = other.id
    answer = await _send(api, p, _page())
    assert [b["text"].split(", ")[1] for b in answer["buttons"]] == ["Кубок", "Вторая"]
    (receipt,) = await _receipts(db)
    assert receipt.status == "which_game" and not await _to(db, world.maria)
    pick = dict(receipt_id=receipt.id, tournament_id=other_id)
    assert (await _bot(api, "/game", world.players[1], **pick)).status_code == 409  # not theirs
    assert "Вторая" in (await _bot(api, "/game", p, **pick)).json()["text"]
    assert (await _bot(api, "/game", p, **pick)).status_code == 409
    cash = (await api.get(f"{A}/cash")).json()
    assert [z["total"] for z in cash["ziina"]] == [0, 25_000]


async def test_i_have_paid_waits_for_an_admin(api, world, db):  # noqa: F811
    p = world.players[0]
    _as(p)
    r = await api.post("/payments/paid-by-link", json={"tournament_id": world.t.id})
    assert r.status_code == 200
    assert (await _book(api, world))["fees_received"] == 0
    game = (await api.get(f"/tournaments/{world.t.id}")).json()
    assert game["payment_link"] == LINK
    mine = next(x for x in game["participants"] if x["user"]["id"] == p.id)
    assert (mine["paid"], mine["payment_review"]) == (False, True)
    # A second tap, now under the bot's message, does not disturb the admins again.
    r = await _bot(api, "/paid", p, tournament_code=world.t.entry_code)
    assert "уже проверяет" in r.json()["text"]
    (message,) = await _to(db, world.maria, "telegram.sendMessage")
    assert "Я оплатил" in message["text"]
    # The receipt settles it, and there is nothing left to decide.
    await _send(api, p, _page())
    first, second = await _receipts(db)
    assert (first.status, second.status) == ("accepted", "accepted")
    assert (await _bot(api, "/decide", world.maria, receipt_id=first.id, action="accept")).status_code == 409
    assert (await _book(api, world))["fees_received"] == 25_000


async def test_cash_on_site_is_a_choice_and_not_a_payment(api, world, db):  # noqa: F811
    p, t = world.players[0], world.t
    _as(p)
    r = await api.post("/payments/pay-in-cash", json={"tournament_id": t.id})
    assert r.status_code == 200 and "250 AED наличными" in r.json()["text"]
    game = (await api.get(f"/tournaments/{t.id}")).json()
    assert {x["user"]["id"]: (x["paid"], x["pays_cash"]) for x in game["participants"]}[p.id] == (False, True)
    assert not await _receipts(db) and not await _to(db, world.maria)
    # Another player chooses in the bot; the books know who, and no money has come.
    other = world.players[1]
    assert (await _bot(api, "/cash", other, tournament_code=t.entry_code)).status_code == 200
    _as(world.maria)
    book = await _book(api, world)
    assert {r["id"] for r in book["roster"] if r["pays_cash"]} == {p.id, other.id}
    assert book["fees_received"] == 0 and all(r["due"] == 25_000 for r in book["roster"])
    # They may still pay by the link.
    await _send(api, p, _page())
    assert (await _book(api, world))["fees_received"] == 25_000
    r = await _bot(api, "/cash", p, tournament_code=t.entry_code)
    assert r.status_code == 409


async def test_leaving_returns_the_fee_to_the_balance(api, world, db, session_factory):  # noqa: F811
    p, t = world.players[0], await db.get(Tournament, world.t.id)
    t.status, t.date = TournamentStatus.registration, str(date.today() + timedelta(days=5))
    await db.commit()
    await _send(api, p, _page())
    (receipt,) = await _receipts(db)
    _as(p)
    assert (await api.post(f"/tournaments/{t.id}/leave")).status_code == 200
    async with session_factory() as s:
        assert await get_balance(s, p.id) == 25_000
    cash = (await api.get(f"{A}/cash")).json()
    assert cash["total"] == 0 and cash["ziina"][0]["total"] == 25_000
    r = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="undo")
    assert r.status_code == 409 and "баланс" in r.json()["detail"]


async def _balance(session_factory, user):
    async with session_factory() as s:
        return await get_balance(s, user.id)


async def test_admin_marks_a_fee_paid_to_ziina(api, world, db, session_factory):  # noqa: F811
    p, other = world.players[0], world.players[1]
    assert [a["no"] for a in (await _book(api, world))["pay_accounts"]] == [1, 2]
    body = {"amount": 10_000, "ziina_account": 2, "request_id": str(uuid4())}
    first = await api.put(f"{world.url}/fees/{p.id}", json=body)
    assert first.json()["ziina"] == "Ziina B"
    assert (await api.put(f"{world.url}/fees/{p.id}", json=body)).json()["id"] == first.json()["id"]
    # The rest by the link, another player in cash: each sum is counted in its own place.
    assert "принят" in (await _send(api, p, _page(amount="150.00")))["text"]
    await api.put(f"{world.url}/fees/{other.id}", json={})
    cash = (await api.get(f"{A}/cash")).json()
    assert (cash["total"], [z["total"] for z in cash["ziina"]]) == (25_000, [15_000, 10_000])
    assert (await _book(api, world))["fees_received"] == 50_000
    # Marked by mistake: it is gone, nobody gets money on the balance.
    assert (await api.delete(f"{A}/entries/{first.json()['id']}")).status_code == 200
    cash = (await api.get(f"{A}/cash")).json()
    assert (cash["total"], [z["total"] for z in cash["ziina"]]) == (25_000, [15_000, 0])
    assert await _balance(session_factory, p) == 0
    r = await api.put(f"{world.url}/fees/{p.id}", json={"ziina_account": 3})
    assert r.status_code == 400


async def test_receipt_fee_undone_in_the_books(api, world, db, session_factory):  # noqa: F811
    p = world.players[0]
    await _send(api, p, _page())
    fee = next(r for r in (await _book(api, world))["roster"] if r["id"] == p.id)["fees"][0]
    assert (await api.delete(f"{A}/entries/{fee['id']}")).status_code == 200
    (receipt,) = await _receipts(db)
    assert receipt.status == "rejected"
    assert (await _book(api, world))["fees_received"] == 0
    assert await _balance(session_factory, p) == 0
    r = await _bot(api, "/decide", world.maria, receipt_id=receipt.id, action="undo")
    assert r.status_code == 409


async def test_cancelled_game_keeps_the_books_straight(api, world, db, session_factory):  # noqa: F811
    """Every way to pay, then the game is off: money stays where it lies, players own it."""
    a, b, c = world.players[:3]
    await _send(api, a, _page())
    await api.put(f"{world.url}/fees/{b.id}", json={"amount": 10_000, "ziina_account": 1})
    await api.put(f"{world.url}/fees/{b.id}", json={"amount": 15_000, "ziina_account": 2})
    await api.put(f"{world.url}/fees/{c.id}", json={})
    async with session_factory() as s:
        await return_all_fees(s, world.t.id, "off", world.maria.id)
        await s.commit()
    assert [await _balance(session_factory, x) for x in (a, b, c)] == [25_000] * 3
    cash = (await api.get(f"{A}/cash")).json()
    assert (cash["total"], [z["total"] for z in cash["ziina"]]) == (25_000, [35_000, 15_000])
    assert cash["on_balances"] == 75_000  # exactly what lies in the box and on both Ziinas
    assert (await _book(api, world))["fees_received"] == 0


async def test_no_link_no_receipts(api, world, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "ziina_link", "javascript:alert(1)")
    monkeypatch.setattr(settings, "ziina_2_link", "")
    assert "нет игр" in (await _send(api, world.players[0], _page()))["text"]
    _as(world.players[0])
    assert (await api.get(f"/tournaments/{world.t.id}")).json()["payment_link"] is None
    assert (await api.post("/payments/paid-by-link", json={"tournament_id": world.t.id})).status_code == 409


async def test_bot_secret_is_required(api, world, db):  # noqa: F811
    for path in ("", "/game", "/decide", "/paid"):
        r = await api.post(f"/internal/receipts{path}", json={})
        assert r.status_code in (401, 422)
        assert await db.scalar(select(func.count()).select_from(PaymentReceipt)) == 0


OWN = "https://pay.ziina.com/Bloomcup/viZRY_vgP?source=app"


async def test_game_has_its_own_link(api, world, db, monkeypatch):  # noqa: F811
    """No account is set up on the server: the link in the game is enough."""
    for name in ("ziina_link", "ziina_2_link", "ziina_payee"):
        monkeypatch.setattr(settings, name, "")
    monkeypatch.setattr(settings, "ziina_title", "")
    p = world.players[0]
    book = await _book(api, world)
    assert book["pay_accounts"] == []
    t = await db.get(Tournament, world.t.id)
    t.format_settings = {**t.format_settings, "payment_link": OWN}
    await db.commit()
    _as(p)
    assert (await api.get(f"/tournaments/{t.id}")).json()["payment_link"] == OWN
    assert (await _book(api, world))["pay_accounts"] == [{"no": 1, "title": "Ziina"}]
    assert "принят" in (await _send(api, p, _page(payee="Elena Ekzamplova")))["text"]
    # Nothing to compare the name with, so the admins see it.
    (photo,) = await _to(db, world.maria, "telegram.sendFile")
    assert "Elena Ekzamplova" in photo["caption"]
    r = await api.put(f"{world.url}/fees/{world.players[1].id}", json={"ziina_account": 1})
    assert r.status_code == 200
    cash = (await api.get(f"{A}/cash")).json()
    assert (cash["total"], cash["ziina"]) == (0, [{"no": 1, "title": "Ziina", "total": 50_000}])
    recent = [{"link": OWN, "title": "Кубок", "price_aed": 250}]
    assert (await api.get(f"{A}/games/payment-links")).json() == recent


async def test_own_link_goes_to_its_owners_account(api, world, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "ziina_2_link", "https://pay.ziina.com/bloomcup")
    t = await db.get(Tournament, world.t.id)
    t.format_settings = {**t.format_settings, "payment_link": OWN, "ziina_account": 1}
    assert game_account(t) == 2
    t.format_settings = {**t.format_settings, "payment_link": "https://pay.ziina.com/other/1"}
    assert game_account(t) == 1


@pytest.mark.parametrize(("link", "good"), [
    (OWN, True), ("https://ziina.com/club", True), ("", True),
    ("http://pay.ziina.com/x/1", False), ("https://pay.ziina.com.evil.io/x", False),
    ("https://evil.io/pay.ziina.com/x", False), ("https://pay.ziina.com/x y", False),
    ("javascript:alert(1)", False), (5, False),
])
async def test_link_is_saved_and_changed(api, world, db, link, good):  # noqa: F811
    t = await db.get(Tournament, world.t.id)
    t.status, t.date = TournamentStatus.registration, str(date.today() + timedelta(days=3))
    await db.commit()
    _as(world.maria)
    body = {
        "title": "Кубок", "format": t.format.value, "date": t.date, "start_time": "10:00",
        "venue_name": "Клуб", "courts_count": 2,
        "format_settings": {"participation_price_aed": 250, "payment_link": link},
    }
    r = await api.patch(f"/tournaments/{world.t.id}", json=body)
    assert r.status_code == (200 if good else 422), r.text
    if good:
        assert r.json()["payment_link"] == (link or LINK)
