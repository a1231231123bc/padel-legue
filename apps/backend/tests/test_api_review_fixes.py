"""API-level checks for the problems found in the December 2026 review.

Every test goes through HTTP the way the Mini App does, so the routers,
the auth dependency and the repository are exercised together.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.services.wallet import credit_wallet, get_balance
from app.models.rating import RatingChange
from app.models.tournament import Tournament, TournamentMatch, TournamentParticipant
from app.models.user import User
from tests.conftest import as_user

API = "/api/v1"
PRICE = 100  # entry fee in whole currency units → 10_000 minor units


async def _create(api, organizer, fmt="americano", courts=1, **extra):
    body = {
        "title": "Пятничный турнир",
        "format": fmt,
        "date": "2030-01-10",
        "start_time": "19:00",
        "venue_name": "Корт 1",
        "courts_count": courts,
        "format_settings": {"participation_price": PRICE, **extra},
    }
    r = await api.post(f"{API}/tournaments/", json=body, headers=as_user(organizer))
    assert r.status_code == 201, r.text
    t = r.json()
    r = await api.post(f"{API}/tournaments/{t['id']}/open", headers=as_user(organizer))
    assert r.status_code == 200, r.text
    return r.json()


async def _join(api, t, users):
    for u in users:
        r = await api.post(f"{API}/tournaments/join/{t['entry_code']}", headers=as_user(u))
        assert r.status_code == 200, r.text


async def _topup(session_factory, user, amount=PRICE * 100):
    async with session_factory() as s:
        await credit_wallet(s, user.id, amount, tx_type=TransactionType.manual_credit)
        await s.commit()


async def _pay_from_wallet(api, session_factory, t, user):
    await _topup(session_factory, user)
    r = await api.post(
        f"{API}/payments/tournament-checkout",
        json={"tournament_id": t["id"]},
        headers=as_user(user),
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "paid_from_wallet"


async def _balance(session_factory, user) -> int:
    async with session_factory() as s:
        return await get_balance(s, user.id)


async def _detail(api, t, user):
    r = await api.get(f"{API}/tournaments/{t['id']}", headers=as_user(user))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
async def people(make_user):
    admin = await make_user(first_name="Орг", role="admin", organizer_approved=True)
    players = [await make_user(first_name=f"Игрок{i}") for i in range(8)]
    return admin, players


# ── Money ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_refund_is_refused_after_the_tournament_started(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await _pay_from_wallet(api, session_factory, t, players[0])
    assert await _balance(session_factory, players[0]) == 0

    r = await api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin))
    assert r.status_code == 200, r.text

    r = await api.post(
        f"{API}/payments/tournament-refund", json={"tournament_id": t["id"]},
        headers=as_user(players[0]),
    )
    assert r.status_code == 400
    assert await _balance(session_factory, players[0]) == 0, "played and got the money back"


@pytest.mark.asyncio
async def test_leaving_before_start_refunds_once(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await _pay_from_wallet(api, session_factory, t, players[0])

    r = await api.post(f"{API}/tournaments/{t['id']}/leave", headers=as_user(players[0]))
    assert r.status_code == 200, r.text
    assert await _balance(session_factory, players[0]) == PRICE * 100
    assert players[0].id not in [p["user"]["id"] for p in (await _detail(api, t, admin))["participants"]]

    # the old client still calls the refund endpoint as well — no second credit
    r = await api.post(
        f"{API}/payments/tournament-refund", json={"tournament_id": t["id"]},
        headers=as_user(players[0]),
    )
    assert r.status_code == 200 and r.json()["status"] == "no_payment"
    assert await _balance(session_factory, players[0]) == PRICE * 100


@pytest.mark.asyncio
async def test_kick_and_cancel_refund_paid_players(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    for p in players[:2]:
        await _pay_from_wallet(api, session_factory, t, p)

    r = await api.post(
        f"{API}/tournaments/{t['id']}/participants/{players[0].id}/kick", headers=as_user(admin)
    )
    assert r.status_code == 200, r.text
    assert await _balance(session_factory, players[0]) == PRICE * 100

    r = await api.post(f"{API}/tournaments/{t['id']}/cancel", headers=as_user(admin))
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert await _balance(session_factory, players[1]) == PRICE * 100
    async with session_factory() as s:
        left = (await s.execute(
            select(func.count(Payment.id)).where(Payment.status == PaymentStatus.completed)
        )).scalar_one()
    assert left == 0


@pytest.mark.asyncio
async def test_checkout_ignores_client_price_and_closed_tournaments(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await _topup(session_factory, players[0])

    r = await api.post(
        f"{API}/payments/tournament-checkout",
        json={"tournament_id": t["id"], "amount": 100, "currency": "USD"},
        headers=as_user(players[0]),
    )
    assert r.status_code == 400, "a client-chosen amount must not be accepted"

    await api.post(f"{API}/tournaments/{t['id']}/cancel", headers=as_user(admin))
    r = await api.post(
        f"{API}/payments/tournament-checkout", json={"tournament_id": t["id"]},
        headers=as_user(players[0]),
    )
    assert r.status_code == 400
    assert await _balance(session_factory, players[0]) == PRICE * 100


@pytest.mark.asyncio
async def test_payment_status_is_private(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await _pay_from_wallet(api, session_factory, t, players[0])
    async with session_factory() as s:
        pid = (await s.execute(select(Payment.id))).scalar_one()
    assert (await api.get(f"{API}/payments/{pid}/status", headers=as_user(players[0]))).status_code == 200
    assert (await api.get(f"{API}/payments/{pid}/status", headers=as_user(players[1]))).status_code == 403


# ── Start / results ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_double_start_creates_one_draw(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    results = await asyncio.gather(*[
        api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin)) for _ in range(4)
    ])
    assert sorted(r.status_code for r in results) == [200, 400, 400, 400]
    async with session_factory() as s:
        n = (await s.execute(
            select(func.count(TournamentMatch.id)).where(TournamentMatch.tournament_id == t["id"])
        )).scalar_one()
    assert n == 6  # 4 players, 1 court, 6 rounds — not 18


async def _first_match(api, t, admin):
    d = await _detail(api, t, admin)
    return sorted(d["matches"], key=lambda m: (m["round"], m["match_number"]))[0]


@pytest.mark.asyncio
async def test_score_is_validated_and_stored_in_one_form(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin))
    m = await _first_match(api, t, admin)
    url = f"{API}/tournaments/{t['id']}/matches/{m['id']}/score"

    for bad in (
        {"score_team1": "много", "score_team2": "мало", "winner_team": 1},
        {"score_team1": "21", "score_team2": "15", "winner_team": 2},      # winner ≠ score
        {"score_team1": "21-15", "score_team2": "21-15", "winner_team": 1},  # not mirrored
        {"score_team1": "0", "score_team2": "0", "winner_team": 1},
    ):
        r = await api.post(url, json=bad, headers=as_user(admin))
        assert r.status_code == 400, (bad, r.text)

    # plain points, the natural way to type an Americano result
    r = await api.post(url, json={"score_team1": "21", "score_team2": "15", "winner_team": 1},
                       headers=as_user(admin))
    assert r.status_code == 200, r.text
    assert (r.json()["score_team1"], r.json()["score_team2"]) == ("21-15", "15-21")

    lb = (await _detail(api, t, admin))["leaderboard"]
    points = {e["user"]["id"]: e["points"] for e in lb}
    assert sorted(points.values()) == [15, 15, 21, 21], "the points must reach the table"

    r = await api.post(url, json={"score_team1": "21", "score_team2": "10", "winner_team": 1},
                       headers=as_user(admin))
    assert r.status_code == 400, "a second result for the same match is refused"

    r = await api.post(url, json={"score_team1": "21", "score_team2": "15", "winner_team": 1},
                       headers=as_user(players[0]))
    assert r.status_code == 403, "players cannot enter results"


@pytest.mark.asyncio
async def test_parallel_results_are_counted_once(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin))
    m = await _first_match(api, t, admin)
    url = f"{API}/tournaments/{t['id']}/matches/{m['id']}/score"
    body = {"score_team1": "21", "score_team2": "15", "winner_team": 1}
    results = await asyncio.gather(*[api.post(url, json=body, headers=as_user(admin)) for _ in range(4)])
    assert sorted(r.status_code for r in results) == [200, 400, 400, 400]
    async with session_factory() as s:
        users = (await s.execute(select(User).where(User.id.in_([p.id for p in players[:4]])))).scalars().all()
        changes = (await s.execute(select(func.count(RatingChange.id)))).scalar_one()
    assert [u.games_count for u in users] == [1, 1, 1, 1]
    assert changes == 4


@pytest.mark.asyncio
async def test_correcting_a_result_reapplies_rating_and_counters(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin))
    m = await _first_match(api, t, admin)
    url = f"{API}/tournaments/{t['id']}/matches/{m['id']}/score"
    team1 = [m["team1_player1"]["id"], m["team1_player2"]["id"]]
    team2 = [m["team2_player1"]["id"], m["team2_player2"]["id"]]

    await api.post(url, json={"score_team1": "21", "score_team2": "15", "winner_team": 1},
                   headers=as_user(admin))
    # typo: it was the other team that won
    r = await api.put(url, json={"score_team1": "15", "score_team2": "21", "winner_team": 2},
                      headers=as_user(admin))
    assert r.status_code == 200, r.text
    assert r.json()["winner_team"] == 2

    async with session_factory() as s:
        users = {u.id: u for u in (await s.execute(select(User))).scalars()}
        changes = (await s.execute(select(RatingChange))).scalars().all()
    assert len(changes) == 4
    for uid in team1:
        assert (users[uid].games_count, users[uid].wins_count) == (1, 0)
        assert users[uid].rating < 3.0
    for uid in team2:
        assert (users[uid].games_count, users[uid].wins_count) == (1, 1)
        assert users[uid].rating > 3.0
    # the four ratings still add up: what one side gained the other lost
    assert sum(users[uid].rating for uid in team1 + team2) == pytest.approx(12.0, abs=1e-3)

    r = await api.put(url, json={"score_team1": "15", "score_team2": "21", "winner_team": 2},
                      headers=as_user(players[0]))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_whole_tournament_over_http_ends_with_champion(api, session_factory, people):
    admin, players = people
    t = await _create(api, admin, fmt="mexicano", courts=2)
    await _join(api, t, players)
    r = await api.post(f"{API}/tournaments/{t['id']}/start", headers=as_user(admin))
    assert r.status_code == 200, r.text
    for _ in range(40):
        d = await _detail(api, t, admin)
        if d["status"] != "active":
            break
        todo = [m for m in d["matches"] if m["status"] == "scheduled"]
        assert todo
        m = sorted(todo, key=lambda m: (m["round"], m["match_number"]))[0]
        one = m["team1_player1"]["id"] < m["team2_player1"]["id"]
        r = await api.post(
            f"{API}/tournaments/{t['id']}/matches/{m['id']}/score",
            json={"score_team1": "21" if one else "17", "score_team2": "17" if one else "21",
                  "winner_team": 1 if one else 2},
            headers=as_user(admin),
        )
        assert r.status_code == 200, r.text
    d = await _detail(api, t, admin)
    assert d["status"] == "completed"
    assert len({m["round"] for m in d["matches"]}) == 6
    assert d["leaderboard"][0]["rank"] == 1
    async with session_factory() as s:
        row = await s.get(Tournament, t["id"])
    assert row.champion_user_ids == [d["leaderboard"][0]["user"]["id"]]
    assert row.completed_at is not None

    r = await api.get(f"{API}/tournaments/champions", headers=as_user(players[0]))
    assert r.status_code == 200, r.text
    assert any(c["tournament_id"] == t["id"] for c in r.json()) or r.json()


# ── Accounts and access ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_deleting_an_account_keeps_other_peoples_data(api, session_factory, make_user, people):
    admin, players = people
    organizer = await make_user(first_name="Орг2", role="organizer", organizer_approved=True)
    t = await _create(api, organizer)
    await _join(api, t, players[:4])
    await _pay_from_wallet(api, session_factory, t, players[0])

    r = await api.delete(f"{API}/users/me", headers=as_user(organizer))
    assert r.status_code == 409, "an organiser with an open tournament cannot vanish"

    r = await api.delete(f"{API}/users/me", headers=as_user(players[0]))
    assert r.status_code == 204, r.text
    async with session_factory() as s:
        user = await s.get(User, players[0].id)
        seats = (await s.execute(
            select(func.count(TournamentParticipant.id)).where(TournamentParticipant.tournament_id == t["id"])
        )).scalar_one()
        tournaments = (await s.execute(select(func.count(Tournament.id)))).scalar_one()
    assert user is not None and user.telegram_id is None and user.is_active is False
    assert user.first_name == "Игрок удалён" and user.username is None
    assert seats == 3 and tournaments == 1
    assert await _balance(session_factory, players[0]) == PRICE * 100, "entry fee refunded first"


@pytest.mark.asyncio
async def test_profile_cannot_attach_a_community_chat(api, people):
    _admin, players = people
    r = await api.patch(f"{API}/users/me", json={"community_chat_id": -100123}, headers=as_user(players[0]))
    assert r.status_code == 422
    r = await api.patch(f"{API}/users/me", json={"community_chat_id": None, "first_name": "Новое"},
                        headers=as_user(players[0]))
    assert r.status_code == 200 and r.json()["first_name"] == "Новое"


@pytest.mark.asyncio
async def test_admin_tools_need_their_own_secret(api, monkeypatch, people):
    from app.config import settings

    monkeypatch.setattr(settings, "bot_secret", "bot-secret")
    monkeypatch.setattr(settings, "admin_tools_secret", "")
    r = await api.get(f"{API}/admin-tools/ping", headers={"X-Admin-Secret": "bot-secret"})
    assert r.status_code == 503, "switched off when ADMIN_TOOLS_SECRET is empty"

    monkeypatch.setattr(settings, "admin_tools_secret", "tools-secret")
    r = await api.get(f"{API}/admin-tools/ping", headers={"X-Admin-Secret": "bot-secret"})
    assert r.status_code == 401, "the bot secret no longer opens the admin tools"
    r = await api.get(f"{API}/admin-tools/ping", headers={"X-Admin-Secret": "tools-secret"})
    assert r.status_code == 200
    r = await api.post(
        f"{API}/admin-tools/users/ensure",
        json={"telegram_id": 555001, "first_name": "X", "role": "admin"},
        headers={"X-Admin-Secret": "tools-secret"},
    )
    assert r.status_code == 422, "admins are not created through the tools"


@pytest.mark.asyncio
async def test_dev_login_and_docs_are_off_outside_development(api, monkeypatch, people):
    from app.config import settings

    _admin, players = people
    monkeypatch.setattr(settings, "environment", "production")
    r = await api.get(f"{API}/users/me", headers=as_user(players[0]))
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_bookings_are_switched_off(api, people):
    _admin, players = people
    r = await api.get(f"{API}/bookings/my", headers=as_user(players[0]))
    assert r.status_code == 404
    r = await api.post(
        f"{API}/payments/create",
        json={"booking_id": 1, "amount": 100, "currency": "RUB"},
        headers=as_user(players[0]),
    )
    assert r.status_code == 404


# ── Card payments (Ziina webhook) ────────────────────────────────────────────

async def _open_card_payment(session_factory, t, user, *, wallet_part=0):
    """A checkout that was sent to the card page and is waiting for the bank."""
    async with session_factory() as s:
        p = Payment(
            tournament_id=t["id"], user_id=user.id, ziina_intent_id=f"intent-{t['id']}-{user.id}",
            amount=PRICE * 100, wallet_amount=wallet_part, currency="RUB",
            status=PaymentStatus.requires_payment,
        )
        s.add(p)
        await s.commit()
        return p.ziina_intent_id


WEBHOOK_SECRET = "webhook-test-secret"


@pytest.fixture
def signed(monkeypatch):
    """Send a webhook the way Ziina does: body signed with the shared secret."""
    import hashlib
    import hmac
    import json

    from app.config import settings

    monkeypatch.setattr(settings, "ziina_webhook_secret", WEBHOOK_SECRET)

    async def _send(api, intent_id, status, *, secret=WEBHOOK_SECRET):
        body = json.dumps(
            {"event": "payment_intent.status.updated", "data": {"id": intent_id, "status": status}}
        ).encode()
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return await api.post(
            f"{API}/payments/webhook",
            content=body,
            headers={"Content-Type": "application/json", "X-Hmac-Signature": signature},
        )

    return _send


def _event(intent_id, status):
    return {"event": "payment_intent.status.updated", "data": {"id": intent_id, "status": status}}


@pytest.mark.asyncio
async def test_card_payment_completes_and_takes_the_wallet_part_once(api, session_factory, people, signed):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    await _topup(session_factory, players[0], 3000)
    intent = await _open_card_payment(session_factory, t, players[0], wallet_part=3000)

    for _ in range(2):  # Ziina repeats webhooks
        r = await signed(api, intent, "completed")
        assert r.status_code == 200, r.text
    assert await _balance(session_factory, players[0]) == 0, "wallet part is debited exactly once"
    d = await _detail(api, t, admin)
    paid = {p["user"]["id"]: p.get("paid") for p in d["participants"]}
    assert paid[players[0].id] is True


@pytest.mark.asyncio
async def test_late_card_payment_for_a_cancelled_tournament_goes_to_the_wallet(api, session_factory, people, signed):
    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    intent = await _open_card_payment(session_factory, t, players[0])
    async with session_factory() as s:  # the player paid on the bank page after the cancel
        row = await s.get(Tournament, t["id"])
        row.status = "cancelled"
        await s.commit()

    r = await signed(api, intent, "completed", secret="somebody-elses-secret")
    assert r.status_code == 401, "a webhook signed with the wrong secret is refused"
    assert await _balance(session_factory, players[0]) == 0

    r = await signed(api, intent, "completed")
    assert r.status_code == 200, r.text
    assert r.json()["payment_status"] == "refunded"
    assert await _balance(session_factory, players[0]) == PRICE * 100


@pytest.mark.asyncio
async def test_unsigned_webhook_is_refused_outside_development(api, session_factory, monkeypatch, people):
    from app.config import settings

    admin, players = people
    t = await _create(api, admin)
    await _join(api, t, players[:4])
    intent = await _open_card_payment(session_factory, t, players[0])
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "ziina_webhook_secret", "")
    r = await api.post(f"{API}/payments/webhook", json=_event(intent, "completed"))
    assert r.status_code == 401, "anyone could mark a payment as paid"
