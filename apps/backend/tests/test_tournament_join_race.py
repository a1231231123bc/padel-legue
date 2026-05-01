"""Race-condition tests for tournament registration.

Pre-fix, two concurrent ``join()`` calls could both observe a slot count of
N-1 and both insert participant rows, yielding N+1 confirmed players. The
``with_for_update()`` lock added in 2026-05 should prevent this.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select

from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.repositories.tournament import TournamentRepository


async def _create_tournament(db, organizer_id: int, max_participants: int = 4) -> Tournament:
    t = Tournament(
        title="Race test",
        format=TournamentFormat.round_robin,
        status=TournamentStatus.registration,
        date="2026-12-01",
        start_time="18:00",
        organizer_id=organizer_id,
        venue_name="X",
        courts_count=max(1, max_participants // 4),
        min_level="D-",
        max_level="C+",
        format_settings={},
        max_participants=max_participants,
    )
    db.add(t)
    await db.commit()
    await db.refresh(t)
    return t


async def _join_with_fresh_session(session_factory, tournament_id: int, user_id: int) -> str:
    """One concurrent join in its own session."""
    async with session_factory() as s:
        repo = TournamentRepository(s)
        t = await repo.get(tournament_id)
        try:
            participant = await repo.join(t, user_id)
            return participant.status
        except Exception as exc:  # noqa: BLE001
            return f"error:{type(exc).__name__}"


@pytest.mark.asyncio
async def test_concurrent_joins_do_not_exceed_max_participants(
    session_factory, db, make_user
):
    organizer = await make_user(first_name="Org")
    tournament = await _create_tournament(db, organizer.id, max_participants=4)

    # 8 concurrent joiners against a 4-slot tournament
    users = [await make_user(first_name=f"P{i}") for i in range(8)]

    results = await asyncio.gather(*[
        _join_with_fresh_session(session_factory, tournament.id, u.id)
        for u in users
    ])

    confirmed = [r for r in results if r == ParticipantStatus.confirmed.value]
    waitlisted = [r for r in results if r == ParticipantStatus.waitlisted.value]
    errors = [r for r in results if r.startswith("error:")]

    # Lock guarantees: exactly max_participants confirmed, the rest waitlisted.
    # Some attempts may legitimately raise (e.g. transient lock contention) but
    # there must NEVER be more confirmed than max_participants.
    assert len(confirmed) == 4, f"expected 4 confirmed, got {len(confirmed)} (errors={errors})"
    assert len(confirmed) + len(waitlisted) + len(errors) == 8

    # Verify in DB too
    rows = (await db.execute(
        select(TournamentParticipant).where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.status == ParticipantStatus.confirmed.value,
        )
    )).scalars().all()
    assert len(rows) == 4


@pytest.mark.asyncio
async def test_join_is_idempotent_under_double_click(
    session_factory, db, make_user
):
    organizer = await make_user(first_name="Org")
    tournament = await _create_tournament(db, organizer.id, max_participants=4)
    user = await make_user(first_name="Eager")

    # Same user joins twice in parallel — only one should succeed.
    results = await asyncio.gather(
        _join_with_fresh_session(session_factory, tournament.id, user.id),
        _join_with_fresh_session(session_factory, tournament.id, user.id),
    )

    successes = [r for r in results if not r.startswith("error:")]
    failures = [r for r in results if r.startswith("error:")]
    assert len(successes) == 1
    assert len(failures) == 1
