"""An admin can move a game to another format while people are signing up."""

from app.models.tournament import ParticipantStatus, Tournament, TournamentFormat, TournamentStatus
from app.repositories.tournament import TournamentRepository

from .test_attendance_and_notices import client  # noqa: F401 — fixture

LINK = "https://pay.ziina.com/club/abc"


async def test_admin_changes_format_with_sign_up_open(client, db, session_factory, make_user):  # noqa: F811
    organizer = await make_user(role="organizer", organizer_approved=True)
    admin = await make_user(role="admin")
    players = [await make_user() for _ in range(4)]
    game = {
        "title": "t", "date": "2027-03-10", "start_time": "19:00:00", "venue_name": "x",
        "courts_count": 1, "min_level": "D-", "max_level": "C+",
    }
    shared = {"participation_price_aed": 150, "payment_link": LINK, "announcement_text": "keep me"}
    t = Tournament(
        **game, format=TournamentFormat.round_robin, status=TournamentStatus.registration,
        organizer_id=organizer.id, max_participants=4,
        format_settings={**shared, "match_duration_minutes": 90, "sets_to_win": 2},
    )
    db.add(t)
    await db.commit()
    async with session_factory() as s:
        repo = TournamentRepository(s)
        for p in players:
            await repo.join(await repo.get(t.id), p.id)

    body = {**game, "format": "king_of_court", "format_settings": {**shared, "rounds": 5}}
    client.user = players[0]
    assert (await client.patch(f"/tournaments/{t.id}", json=body)).status_code == 403

    client.user = admin
    r = await client.patch(f"/tournaments/{t.id}", json=body)
    assert r.status_code == 200, r.text
    changed = r.json()
    assert changed["format"] == "king_of_court"
    assert changed["status"] == "registration"
    assert changed["payment_link"] == LINK
    settings = changed["format_settings"]
    assert settings["rounds"] == 5
    assert {k: settings[k] for k in shared} == shared
    assert "sets_to_win" not in settings
    assert [p["status"] for p in changed["participants"]] == [ParticipantStatus.confirmed.value] * 4

    # The game is then played in the new format.
    async with session_factory() as s:
        repo = TournamentRepository(s)
        await repo.start(await repo.get(t.id))
    async with session_factory() as s:
        assert len((await TournamentRepository(s).get(t.id)).matches) == 1

    # After the start the format is fixed: the matches are already drawn.
    r = await client.patch(f"/tournaments/{t.id}", json={**body, "format": "americano"})
    assert r.status_code == 400
