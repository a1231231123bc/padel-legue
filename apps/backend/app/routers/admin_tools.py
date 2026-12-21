"""Admin tooling API — non-Telegram administration of tournaments.

Lets a separately-deployed admin SPA do organiser actions (start a
tournament, submit scores, declare walkovers) without going through the
Telegram WebApp initData flow. Its own secret ``ADMIN_TOOLS_SECRET`` gates
everything (deliberately not the bot's ``BOT_SECRET``: a leaked bot secret
must not hand out tournament administration). Leave it empty to switch the
admin tools off.

CORS is permissive (`*`) for these paths because the admin SPA lives on a
different origin (Vercel project) — the secret is the auth boundary, not
the origin.
"""

from __future__ import annotations

import hmac
import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.tournament import (
    Tournament,
    TournamentFormat,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User
from app.repositories.tournament import TournamentRepository

logger = logging.getLogger(__name__)
router = APIRouter()


def _verify(x_admin_secret: str | None = Header(None, alias="X-Admin-Secret")) -> None:
    expected = settings.admin_tools_secret
    if not expected:
        raise HTTPException(status_code=503, detail="Admin tools not configured")
    if not x_admin_secret or not hmac.compare_digest(
        x_admin_secret.encode(), expected.encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid admin secret")


@router.get("/ping")
async def ping(_: None = Depends(_verify)) -> dict:
    return {"ok": True, "ts": datetime.now(UTC).isoformat()}


@router.get("/tournaments")
async def list_tournaments(
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Recent tournaments (last 60 days + all upcoming)."""
    cutoff = (datetime.now(UTC) - timedelta(days=60)).date().isoformat()
    rows = (await db.execute(text("""
        SELECT id, title, status::text AS status, format::text AS format, date,
               max_participants, entry_code, organizer_id,
               (SELECT count(*) FROM tournament_participants tp
                WHERE tp.tournament_id=t.id AND tp.status='confirmed') AS confirmed_count,
               (SELECT count(*) FROM tournament_matches m WHERE m.tournament_id=t.id) AS matches_count
        FROM tournaments t
        WHERE t.date >= :cutoff
        ORDER BY t.date DESC, t.id DESC
        LIMIT 100
    """), {"cutoff": cutoff})).mappings().all()
    return [dict(r) for r in rows]


@router.get("/tournaments/{tournament_id}/leaderboard")
async def get_leaderboard(
    tournament_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Computed leaderboard for any tournament — admin/debug view.

    The regular ``/tournaments/{id}`` payload also serves this, but
    requires Telegram-WebApp auth. This route is purely behind the
    admin secret, so smoke-test scripts and the admin SPA can read it.
    """
    repo = TournamentRepository(db)
    t = await repo.get(tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    entries = repo.compute_leaderboard(t)
    return [
        {
            "rank": e.rank,
            "user_id": e.user.id,
            "first_name": e.user.first_name,
            "last_name": e.user.last_name,
            "level": e.user.level,
            "points": e.points,
            "wins": e.wins,
            "losses": e.losses,
            "sets_won": e.sets_won,
            "sets_lost": e.sets_lost,
        }
        for e in entries
    ]


@router.get("/tournaments/{tournament_id}")
async def get_tournament(
    tournament_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    t = await repo.get(tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")

    def _user(u) -> dict | None:
        if not u:
            return None
        return {"id": u.id, "first_name": u.first_name,
                "last_name": u.last_name, "level": u.level}

    return {
        "id": t.id,
        "title": t.title,
        "status": t.status.value,
        "format": t.format.value,
        "date": t.date,
        "start_time": t.start_time,
        "venue_name": t.venue_name,
        "courts_count": t.courts_count,
        "max_participants": t.max_participants,
        "entry_code": t.entry_code,
        "organizer": _user(t.organizer),
        "champion_user_ids": t.champion_user_ids,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "participants": [
            {
                "id": p.id,
                "user": _user(p.user),
                "partner": _user(p.partner),
                "status": p.status,
            }
            for p in sorted(t.participants, key=lambda x: x.id)
        ],
        "matches": [
            {
                "id": m.id,
                "round": m.round,
                "match_number": m.match_number,
                "court_number": m.court_number,
                "scheduled_time": m.scheduled_time,
                "status": m.status.value,
                "is_walkover": m.is_walkover,
                "score_team1": m.score_team1,
                "score_team2": m.score_team2,
                "winner_team": m.winner_team,
                "team1_player1": _user(m.team1_player1),
                "team1_player2": _user(m.team1_player2),
                "team2_player1": _user(m.team2_player1),
                "team2_player2": _user(m.team2_player2),
            }
            for m in sorted(t.matches, key=lambda x: (x.round, x.match_number))
        ],
    }


class EnsureUserBody(BaseModel):
    telegram_id: int
    first_name: str
    last_name: str | None = None
    level: str = "C"
    role: str = "user"


@router.post("/users/ensure")
async def ensure_user(
    body: EnsureUserBody,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Idempotent user upsert by telegram_id.

    Used by the play_tournament.py CLI to set up an organizer + bots
    without going through the Telegram WebApp flow.
    """
    # Admin rights are granted in the app by an existing admin, never here.
    if body.role not in ("user", "organizer"):
        raise HTTPException(status_code=422, detail="role must be 'user' or 'organizer'")
    existing = (await db.execute(
        select(User).where(User.telegram_id == body.telegram_id)
    )).scalar_one_or_none()
    if existing:
        return {"id": existing.id, "telegram_id": existing.telegram_id, "created": False}
    u = User(
        telegram_id=body.telegram_id,
        first_name=body.first_name,
        last_name=body.last_name,
        level=body.level,
        role=body.role,
        is_active=True,
        organizer_approved=(body.role in ("admin", "organizer", "superadmin")),
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return {"id": u.id, "telegram_id": u.telegram_id, "created": True}


class CreateTournamentBody(BaseModel):
    title: str
    format: str  # one of TournamentFormat values
    date: str    # YYYY-MM-DD
    start_time: str = "18:00"
    courts_count: int = 1
    max_participants: int = 8
    organizer_telegram_id: int  # who owns this tournament
    venue_name: str = "Demo court"
    fill_with_bots: int = 0  # also create N synthetic users + register them
    # Optional per-format overrides (e.g. {"rounds": 5, "target_games": 21}).
    format_settings: dict | None = None


@router.post("/tournaments")
async def create_tournament(
    body: CreateTournamentBody,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    fmt = TournamentFormat(body.format)
    organizer = (await db.execute(
        select(User).where(User.telegram_id == body.organizer_telegram_id)
    )).scalar_one_or_none()
    if not organizer:
        raise HTTPException(status_code=404, detail="Organizer not found")

    t = Tournament(
        title=body.title,
        format=fmt,
        status=TournamentStatus.registration,
        date=body.date,
        start_time=body.start_time,
        organizer_id=organizer.id,
        venue_name=body.venue_name,
        courts_count=body.courts_count,
        min_level="D-",
        max_level="C+",
        format_settings=body.format_settings or {},
        max_participants=body.max_participants,
    )
    db.add(t)
    await db.commit()
    await db.refresh(t)

    # Optionally fill with synthetic bot participants for testing.
    if body.fill_with_bots > 0:
        n = min(body.fill_with_bots, body.max_participants - 1)  # leave a slot for organizer
        # Always include organizer first
        db.add(TournamentParticipant(
            tournament_id=t.id, user_id=organizer.id, status="confirmed"
        ))
        for i in range(n):
            tg = -91000 - i
            existing = (await db.execute(
                select(User).where(User.telegram_id == tg)
            )).scalar_one_or_none()
            if existing:
                u = existing
            else:
                u = User(
                    telegram_id=tg,
                    first_name=f"Test_Bot_{i+1}",
                    last_name="🤖",
                    level=["D", "D+", "C-", "C", "C+", "C", "D+", "D"][i % 8],
                    role="user", is_active=True,
                )
                db.add(u)
                await db.flush()
            db.add(TournamentParticipant(
                tournament_id=t.id, user_id=u.id, status="confirmed"
            ))
        await db.commit()

    return {"id": t.id, "entry_code": t.entry_code, "status": t.status.value}


@router.post("/tournaments/{tournament_id}/start")
async def start_tournament(
    tournament_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    t = await repo.get(tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    try:
        t = await repo.start(t)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": t.id, "status": t.status.value, "matches": len(t.matches)}


@router.post("/tournaments/{tournament_id}/cancel")
async def cancel_tournament(
    tournament_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    t = await repo.get(tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    try:
        t, refunded = await repo.cancel(t)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": t.id, "status": "cancelled", "refunded": refunded}


@router.delete("/tournaments/{tournament_id}")
async def delete_tournament(
    tournament_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    t = await repo.get(tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")
    # Only something that is over: deleting a live tournament would drop
    # paid entries without a refund. Cancel it first (that refunds).
    if t.status not in (TournamentStatus.draft, TournamentStatus.cancelled):
        raise HTTPException(status_code=400, detail="Cancel the tournament before deleting it")
    await db.delete(t)
    await db.commit()
    return {"deleted": tournament_id}


class ScoreBody(BaseModel):
    score_team1: str
    score_team2: str
    winner_team: int  # 1 or 2


@router.post("/matches/{match_id}/score")
async def submit_match_score(
    match_id: int,
    body: ScoreBody,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    m = await repo.get_match(match_id)
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    # Use the organiser of the tournament as the submitter so audit makes sense.
    organizer_id = (await db.execute(
        select(Tournament.organizer_id).where(Tournament.id == m.tournament_id)
    )).scalar_one()
    try:
        await repo.submit_score(
            m,
            submitter_id=organizer_id,
            score_team1=body.score_team1,
            score_team2=body.score_team2,
            winner_team=body.winner_team,
            force_complete=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "match_id": match_id}


class WalkoverBody(BaseModel):
    winner_team: int


@router.post("/matches/{match_id}/walkover")
async def declare_walkover(
    match_id: int,
    body: WalkoverBody,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    repo = TournamentRepository(db)
    m = await repo.get_match(match_id)
    if not m:
        raise HTTPException(status_code=404, detail="Match not found")
    organizer_id = (await db.execute(
        select(Tournament.organizer_id).where(Tournament.id == m.tournament_id)
    )).scalar_one()
    try:
        await repo.walkover(m, winner_team=body.winner_team, submitter_id=organizer_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "match_id": match_id}


@router.delete("/tournaments/{tournament_id}/matches/{match_id}/score")
async def reset_match_score(
    tournament_id: int,
    match_id: int,
    _: None = Depends(_verify),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Erase a match result — when a wrong one was entered.

    Takes back the rating change and the games / wins counters, reopens a
    tournament that this result had finished, and removes the next round if
    it was built from this result and nobody has played in it yet.
    """
    repo = TournamentRepository(db)
    m = await repo.get_match(match_id)
    if not m or m.tournament_id != tournament_id:
        raise HTTPException(status_code=404, detail="Match not found")
    try:
        await repo.reset_match(m)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "match_id": match_id}
