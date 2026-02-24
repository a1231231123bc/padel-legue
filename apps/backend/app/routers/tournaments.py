from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.tournament import MatchStatus, TournamentStatus
from app.models.user import User
from app.repositories.tournament import TournamentRepository
from app.schemas.tournament import (
    MatchResponse,
    SubmitScoreRequest,
    TournamentCreate,
    TournamentDetailResponse,
    TournamentResponse,
)

router = APIRouter()


def _to_response(t, leaderboard=None) -> dict:
    """Convert ORM Tournament → dict for serialisation."""
    base = {
        'id': t.id,
        'title': t.title,
        'description': t.description,
        'format': t.format,
        'status': t.status,
        'date': t.date,
        'start_time': t.start_time,
        'venue_name': t.venue_name,
        'courts_count': t.courts_count,
        'max_participants': t.max_participants,
        'entry_code': t.entry_code,
        'created_at': t.created_at,
        'organizer': t.organizer,
        'participant_count': len(t.participants),
    }
    if leaderboard is not None:
        base['participants'] = t.participants
        base['matches'] = t.matches
        base['leaderboard'] = leaderboard
    return base


# ── List ──────────────────────────────────────────────────────────────────────

@router.get('/', response_model=list[TournamentResponse])
async def list_tournaments(
    all: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournaments = await repo.list_all() if all else await repo.list_open()
    return [_to_response(t) for t in tournaments]


# ── Create ────────────────────────────────────────────────────────────────────

@router.post('/', response_model=TournamentResponse, status_code=status.HTTP_201_CREATED)
async def create_tournament(
    body: TournamentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    try:
        tournament = await repo.create(
            title=body.title,
            description=body.description,
            format=body.format,
            booking_date=body.date,
            start_time=body.start_time,
            organizer_id=current_user.id,
            venue_name=body.venue_name,
            courts_count=body.courts_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _to_response(tournament)


# ── Get detail ────────────────────────────────────────────────────────────────

@router.get('/by-code/{entry_code}', response_model=TournamentDetailResponse)
async def get_tournament_by_code(
    entry_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get_by_code(entry_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    leaderboard = repo.compute_leaderboard(tournament)
    return _to_response(tournament, leaderboard=leaderboard)


@router.get('/{tournament_id}', response_model=TournamentDetailResponse)
async def get_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    leaderboard = repo.compute_leaderboard(tournament)
    return _to_response(tournament, leaderboard=leaderboard)


# ── Open registration ─────────────────────────────────────────────────────────

@router.post('/{tournament_id}/open', response_model=TournamentResponse)
async def open_registration(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if tournament.organizer_id != current_user.id:
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.draft:
        raise HTTPException(status_code=400, detail='Tournament is not in draft status')
    # Backward compatibility: old drafts may have organizer missing in participants.
    await repo.ensure_participant(tournament.id, current_user.id)
    tournament = await repo.set_status(tournament, TournamentStatus.registration)
    return _to_response(tournament)


# ── Join by entry code ────────────────────────────────────────────────────────

@router.post('/join/{entry_code}', response_model=TournamentResponse)
async def join_tournament(
    entry_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get_by_code(entry_code.upper())
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    try:
        await repo.join(tournament, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    tournament = await repo.get(tournament.id)  # type: ignore[arg-type]
    return _to_response(tournament)


# ── Start tournament ──────────────────────────────────────────────────────────

@router.post('/{tournament_id}/start', response_model=TournamentDetailResponse)
async def start_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if tournament.organizer_id != current_user.id:
        raise HTTPException(status_code=403, detail='Not the organizer')
    try:
        tournament = await repo.start(tournament)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    leaderboard = repo.compute_leaderboard(tournament)
    return _to_response(tournament, leaderboard=leaderboard)


# ── Cancel tournament ────────────────────────────────────────────────────────

@router.post('/{tournament_id}/cancel', response_model=TournamentResponse)
async def cancel_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if tournament.organizer_id != current_user.id:
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status in (TournamentStatus.completed, TournamentStatus.cancelled):
        raise HTTPException(status_code=400, detail='Tournament cannot be cancelled')

    tournament = await repo.set_status(tournament, TournamentStatus.cancelled)
    return _to_response(tournament)


# ── Complete tournament ──────────────────────────────────────────────────────

@router.post('/{tournament_id}/complete', response_model=TournamentResponse)
async def complete_tournament(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')
    if tournament.organizer_id != current_user.id:
        raise HTTPException(status_code=403, detail='Not the organizer')
    if tournament.status != TournamentStatus.active:
        raise HTTPException(status_code=400, detail='Only active tournament can be completed')
    if not tournament.matches:
        raise HTTPException(status_code=400, detail='Tournament has no matches')
    if any(match.status != MatchStatus.completed for match in tournament.matches):
        raise HTTPException(status_code=400, detail='Not all matches are completed yet')

    tournament = await repo.set_status(tournament, TournamentStatus.completed)
    return _to_response(tournament)


# ── Submit match score ────────────────────────────────────────────────────────

@router.post('/{tournament_id}/matches/{match_id}/score', response_model=MatchResponse)
async def submit_score(
    tournament_id: int,
    match_id: int,
    body: SubmitScoreRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = TournamentRepository(db)
    tournament = await repo.get(tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail='Tournament not found')

    match = await repo.get_match(match_id)
    if not match or match.tournament_id != tournament_id:
        raise HTTPException(status_code=404, detail='Match not found')

    try:
        match = await repo.submit_score(
            match,
            submitter_id=current_user.id,
            score_team1=body.score_team1,
            score_team2=body.score_team2,
            winner_team=body.winner_team,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return match
