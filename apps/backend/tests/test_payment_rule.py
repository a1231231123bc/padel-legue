"""Pavel's hard rule (23 Dec 2026): in a paid game with a payment link a player
can always pay BOTH in cash on site and by the link.

If a test here fails, a payment option has disappeared. Bring it back; do not
change the test without Pavel's word. The app's own buttons are checked in
apps/frontend/src/pages/paymentRule.test.tsx.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentStatus
from app.services.game_reminder import process_game_reminders
from scripts.check_payment_rule import main, missing_ways

from .test_accounting import api, world  # noqa: F401 — fixtures
from .test_fee_leaks import _as

LINK = "https://pay.ziina.com/club/rule"


@pytest.fixture(params=["", "key"], ids=["cash-and-link", "cards-on"])
def sent(request, monkeypatch):
    """What the bot sends on a sign-up; the rule holds with card payments on too."""
    messages = []

    async def _send(**kwargs):
        from app.services.telegram_notifications import _pay_or_decline_reply_markup

        messages.append((kwargs["text"], _pay_or_decline_reply_markup(
            kwargs["entry_code"], kwargs.get("lang"), kwargs.get("pay_link"),
        )))
        return None

    async def _none(*_a, **_k):
        return None

    for module in ("tournaments", "internal"):
        monkeypatch.setattr(f"app.routers.{module}.send_pay_or_decline_message", _send)
    monkeypatch.setattr("app.routers.internal.edit_telegram_message", _none)
    for name, value in {
        "bot_secret": "b", "ziina_api_key": request.param, "ziina_webhook_secret": request.param,
        "ziina_test_mode": False, "game_reminder_hours": 2, "attendance_confirm_hours": 0,
    }.items():
        monkeypatch.setattr(settings, name, value)
    return messages


@pytest.fixture
async def paid_game(db, world):  # noqa: F811
    t = await db.get(Tournament, world.t.id)
    t.status, t.date, t.max_participants = TournamentStatus.registration, "2099-01-10", 8
    t.format_settings = {"participation_price_aed": 250, "payment_link": LINK}
    await db.commit()
    return t


def test_every_keyboard_of_the_bot():
    main()


def test_the_check_notices_a_lost_button():
    assert missing_ways({"inline_keyboard": []}) == ["the payment link", "cash on site"]


@pytest.mark.parametrize("where", ["app", "bot"])
async def test_sign_up_message(api, paid_game, make_user, sent, where):  # noqa: F811
    p = await make_user(first_name="New")
    if where == "app":
        _as(p)
        r = await api.post(f"/tournaments/join/{paid_game.entry_code}")
    else:
        r = await api.post("/internal/join-from-callback", headers={"X-Bot-Secret": "b"}, json={
            "telegram_id": p.telegram_id, "first_name": "New",
            "tournament_code": paid_game.entry_code, "chat_id": -1, "message_id": 1,
        })
    assert r.status_code == 200, r.text
    [(text, markup)] = sent
    assert missing_ways(markup, LINK, paid_game.entry_code) == []
    assert "аличными" in text and "по кнопке" in text


async def test_reminder(session_factory, paid_game, world, sent):  # noqa: F811
    start = datetime(2099, 1, 10, 14, 0, tzinfo=UTC)  # 18:00 in Dubai
    async with session_factory() as s:
        assert await process_game_reminders(s, start - timedelta(hours=2)) == 4
        await s.commit()
        rows = [r.payload for r in (await s.scalars(select(Outbox))).all()]
    for player in world.players:
        [message] = [m for m in rows if m["chat_id"] == player.telegram_id]
        assert missing_ways(message["reply_markup"], LINK, paid_game.entry_code) == []


async def test_both_ways_work(api, paid_game, world, sent):  # noqa: F811
    """The app gets the link; cash can be chosen, and the link still works after it."""
    by_app, by_bot = world.players[:2]
    _as(by_app)
    body = {"tournament_id": paid_game.id}
    assert (await api.get(f"/tournaments/{paid_game.id}")).json()["payment_link"] == LINK
    assert (await api.post("/payments/pay-in-cash", json=body)).status_code == 200
    assert (await api.get(f"/tournaments/{paid_game.id}")).json()["payment_link"] == LINK
    assert (await api.post("/payments/paid-by-link", json=body)).status_code == 200
    for action in ("cash", "paid"):
        r = await api.post(f"/internal/receipts/{action}", headers={"X-Bot-Secret": "b"}, json={
            "telegram_id": by_bot.telegram_id, "tournament_code": paid_game.entry_code,
        })
        assert r.status_code == 200, r.text
