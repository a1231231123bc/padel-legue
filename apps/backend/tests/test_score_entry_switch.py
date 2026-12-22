"""The organizer can let players enter scores, or stop it, during the game."""

from app.models.tournament import Tournament, TournamentFormat, TournamentStatus
from app.repositories.tournament import TournamentRepository

from .test_attendance_and_notices import client  # noqa: F401 — fixture


async def test_switch_during_the_game(client, db, session_factory, make_user):  # noqa: F811
    organizer = await make_user(role="organizer", organizer_approved=True)
    players = [await make_user() for _ in range(4)]
    t = Tournament(
        title="t", format=TournamentFormat.americano, status=TournamentStatus.registration,
        date="2027-03-10", start_time="19:00:00", organizer_id=organizer.id, venue_name="x",
        courts_count=1, min_level="D-", max_level="C+", max_participants=4,
        format_settings={"score_entry": "organizer", "announcement_text": "keep me"},
    )
    db.add(t)
    await db.commit()
    async with session_factory() as s:
        repo = TournamentRepository(s)
        for p in players:
            await repo.join(await repo.get(t.id), p.id)
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(t.id))
    async with session_factory() as s:
        match = min((await TournamentRepository(s).get(t.id)).matches, key=lambda m: m.id)
    score = {"score_team1": "21", "score_team2": "15", "winner_team": 1}
    score_url = f"/tournaments/{t.id}/matches/{match.id}/score"
    switch_url = f"/tournaments/{t.id}/score-entry"

    client.user = next(p for p in players if p.id == match.team1_player1_id)
    assert (await client.post(score_url, json=score)).status_code == 403
    assert (await client.put(switch_url, json={"score_entry": "participants"})).status_code == 403

    client.user = organizer
    r = await client.put(switch_url, json={"score_entry": "participants"})
    assert r.status_code == 200
    assert r.json()["format_settings"] == {
        "score_entry": "participants", "announcement_text": "keep me",
    }
    assert (await client.put(switch_url, json={"score_entry": "all"})).status_code == 422

    client.user = next(p for p in players if p.id == match.team1_player1_id)
    assert (await client.post(score_url, json=score)).status_code == 200
