from datetime import datetime
from typing import Optional
from pydantic import BaseModel, field_validator

from app.models.tournament import TournamentFormat, TournamentStatus, MatchStatus


# ── Shared user snippet ──────────────────────────────────────────────────────

class UserSnippet(BaseModel):
    id: int
    first_name: str
    last_name: Optional[str] = None
    username: Optional[str] = None
    rating: float

    model_config = {'from_attributes': True}


# ── Tournament ───────────────────────────────────────────────────────────────

class TournamentCreate(BaseModel):
    title: str
    description: Optional[str] = None
    format: TournamentFormat
    date: str                   # YYYY-MM-DD
    start_time: str             # HH:MM
    court_ids: list[int]        # courts to book automatically
    duration_hours: float = 1.5 # booking duration per court slot

    @field_validator('start_time')
    @classmethod
    def normalise_time(cls, v: str) -> str:
        if len(v) == 5:
            return v + ':00'
        return v


class TournamentResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    format: TournamentFormat
    status: TournamentStatus
    date: str
    start_time: str
    max_participants: int
    entry_code: str
    organizer: UserSnippet
    participant_count: int = 0
    courts_count: int = 0
    created_at: datetime

    model_config = {'from_attributes': True}


# ── Participant ──────────────────────────────────────────────────────────────

class ParticipantResponse(BaseModel):
    id: int
    user: UserSnippet
    partner: Optional[UserSnippet] = None
    seed: Optional[int] = None

    model_config = {'from_attributes': True}


# ── Match ────────────────────────────────────────────────────────────────────

class MatchResponse(BaseModel):
    id: int
    round: int
    match_number: int
    scheduled_time: Optional[str] = None
    court_id: Optional[int] = None
    team1_player1: Optional[UserSnippet] = None
    team1_player2: Optional[UserSnippet] = None
    team2_player1: Optional[UserSnippet] = None
    team2_player2: Optional[UserSnippet] = None
    status: MatchStatus
    score_team1: Optional[str] = None
    score_team2: Optional[str] = None
    winner_team: Optional[int] = None

    model_config = {'from_attributes': True}


class SubmitScoreRequest(BaseModel):
    score_team1: str    # e.g. "6-4, 7-5"
    score_team2: str    # e.g. "4-6, 5-7"
    winner_team: int    # 1 or 2

    @field_validator('winner_team')
    @classmethod
    def check_winner(cls, v: int) -> int:
        if v not in (1, 2):
            raise ValueError('winner_team must be 1 or 2')
        return v


# ── Leaderboard ──────────────────────────────────────────────────────────────

class LeaderboardEntry(BaseModel):
    rank: int
    user: UserSnippet
    partner: Optional[UserSnippet] = None
    wins: int
    losses: int
    points: int         # win=3, draw=1, loss=0
    sets_won: int
    sets_lost: int
    set_diff: int


class TournamentDetailResponse(TournamentResponse):
    participants: list[ParticipantResponse] = []
    matches: list[MatchResponse] = []
    leaderboard: list[LeaderboardEntry] = []
