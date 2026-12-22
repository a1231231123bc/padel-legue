"""Deleting a tournament erases its traces, but never recorded money."""

from datetime import date

from sqlalchemy import func, select

from app.domains.accounting.models import AccountingEntry
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.models.rating import RatingChange
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentMatch,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.repositories.tournament import TournamentRepository

from .test_attendance_and_notices import _sent, client  # noqa: F401 — fixture


async def _tournament(db, session_factory, organizer, players, status=TournamentStatus.registration):
    t = Tournament(
        title="Тест", format=TournamentFormat.americano, status=TournamentStatus.registration,
        date="2027-03-10", start_time="19:00:00", organizer_id=organizer.id, venue_name="x",
        courts_count=1, min_level="D-", max_level="C+", max_participants=4,
        format_settings={"score_entry": "organizer"},
    )
    db.add(t)
    await db.commit()
    async with session_factory() as s:
        repo = TournamentRepository(s)
        for p in players:
            await repo.join(await repo.get(t.id), p.id)
    if status != TournamentStatus.registration:
        async with session_factory() as s:
            repo = TournamentRepository(s)
            await repo.set_status(await repo.get(t.id), status)
    return t


async def _count(session_factory, model) -> int:
    async with session_factory() as s:
        return await s.scalar(select(func.count()).select_from(model))


async def _stats(session_factory, players):
    async with session_factory() as s:
        users = await s.scalars(
            select(User).where(User.id.in_([p.id for p in players])).order_by(User.id)
        )
        return [(u.rating, u.games_count, u.wins_count) for u in users]


async def test_delete_played_game_restores_ratings(client, db, session_factory, make_user):  # noqa: F811
    organizer = await make_user(role="organizer", organizer_approved=True)
    admin = await make_user(role="admin")
    players = [await make_user() for _ in range(4)]
    before = await _stats(session_factory, players)
    t = await _tournament(db, session_factory, organizer, players)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(t.id))
    async with session_factory() as s:
        matches = sorted((await TournamentRepository(s).get(t.id)).matches, key=lambda m: m.id)
    client.user = organizer
    for m in matches[:2]:
        r = await client.post(
            f"/tournaments/{t.id}/matches/{m.id}/score",
            json={"score_team1": "21", "score_team2": "15", "winner_team": 1},
        )
        assert r.status_code == 200
    assert await _stats(session_factory, players) != before

    client.user = players[0]
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 403
    client.user = await make_user(role="organizer", organizer_approved=True)
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 403

    client.user = admin  # not the one who created it
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 204
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 404
    assert await _stats(session_factory, players) == before
    for model in (Tournament, TournamentMatch, TournamentParticipant, RatingChange):
        assert await _count(session_factory, model) == 0


async def test_players_are_told_only_about_an_unfinished_game(
    client, db, session_factory, make_user  # noqa: F811
):
    client.user = organizer = await make_user(role="organizer", organizer_approved=True)
    for status, messages in (
        (TournamentStatus.registration, 1),
        (TournamentStatus.active, 1),
        (TournamentStatus.completed, 0),
        (TournamentStatus.cancelled, 0),
        (TournamentStatus.draft, 0),
    ):
        player = await make_user()
        t = await _tournament(db, session_factory, organizer, [player], status)
        assert (await client.delete(f"/tournaments/{t.id}")).status_code == 204
        sent = [
            p["text"] for p in await _sent(session_factory, player.telegram_id)
            if "Турнир отменен" in p["text"]
        ]
        assert sent == ["⛔ Турнир отменен: Тест"] * messages, status


async def test_card_payment_is_returned(client, db, session_factory, make_user):  # noqa: F811
    client.user = organizer = await make_user(role="organizer", organizer_approved=True)
    player = await make_user()
    t = await _tournament(db, session_factory, organizer, [player])
    db.add(Payment(
        tournament_id=t.id, user_id=player.id, ziina_intent_id="x", amount=5000,
        status=PaymentStatus.completed,
    ))
    await db.commit()
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 204
    async with session_factory() as s:
        assert (await s.scalar(select(Payment))).status == PaymentStatus.refunded
    assert "средства возвращены" in (await _sent(session_factory, player.telegram_id))[-1]["text"]


async def test_recorded_money_blocks_deleting(client, db, session_factory, make_user):  # noqa: F811
    client.user = organizer = await make_user(role="admin")
    t = await _tournament(db, session_factory, organizer, [])
    entry = AccountingEntry(
        kind="expense", tournament_id=t.id, title="Мячи", amount=100,
        occurred_on=date(2027, 3, 10), created_by_id=organizer.id,
    )
    db.add(entry)
    await db.commit()
    r = await client.delete(f"/tournaments/{t.id}")
    assert r.status_code == 409 and "бухгалтерии" in r.json()["detail"]
    entry.deleted_at = func.now()
    await db.commit()
    assert (await client.delete(f"/tournaments/{t.id}")).status_code == 204
