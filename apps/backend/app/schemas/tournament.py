from datetime import datetime

from pydantic import BaseModel, field_validator

from app.models.tournament import MatchStatus, TournamentFormat, TournamentStatus

# ── Shared user snippet ──────────────────────────────────────────────────────

class UserSnippet(BaseModel):
    id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    rating: float

    model_config = {'from_attributes': True}


# ── Tournament ───────────────────────────────────────────────────────────────

class TournamentCreate(BaseModel):
    title: str
    description: str | None = None
    format: TournamentFormat
    date: str           # YYYY-MM-DD
    start_time: str     # HH:MM
    venue_name: str
    courts_count: int = 1

    @field_validator('start_time')
    @classmethod
    def normalise_time(cls, v: str) -> str:
        if len(v) == 5:
            return v + ':00'
        return v


class TournamentResponse(BaseModel):
    id: int
    title: str
    description: str | None = None
    format: TournamentFormat
    status: TournamentStatus
    date: str
    start_time: str
    venue_name: str = ''
    courts_count: int = 0
    max_participants: int
    entry_code: str
    organizer: UserSnippet
    participant_count: int = 0
    participants: list['ParticipantResponse'] = []
    created_at: datetime

    model_config = {'from_attributes': True}


# ── Participant ──────────────────────────────────────────────────────────────

class ParticipantResponse(BaseModel):
    id: int
    user: UserSnippet
    partner: UserSnippet | None = None
    seed: int | None = None

    model_config = {'from_attributes': True}


# ── Match ────────────────────────────────────────────────────────────────────

class MatchResponse(BaseModel):
    id: int
    round: int
    match_number: int
    scheduled_time: str | None = None
    court_id: int | None = None
    team1_player1: UserSnippet | None = None
    team1_player2: UserSnippet | None = None
    team2_player1: UserSnippet | None = None
    team2_player2: UserSnippet | None = None
    status: MatchStatus
    score_team1: str | None = None
    score_team2: str | None = None
    winner_team: int | None = None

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


class ReplaceParticipantRequest(BaseModel):
    new_user_id: int | None = None
    new_username: str | None = None

    @field_validator('new_username')
    @classmethod
    def normalize_username(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().lstrip('@')
        return v or None


# ── Leaderboard ──────────────────────────────────────────────────────────────

class LeaderboardEntry(BaseModel):
    rank: int
    user: UserSnippet
    partner: UserSnippet | None = None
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
