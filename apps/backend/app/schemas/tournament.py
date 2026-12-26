import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.payments.accounts import is_payment_link
from app.models.tournament import MatchStatus, TournamentFormat, TournamentStatus
from app.models.user import UserLevel

LEVEL_ORDER = ['D-', 'D', 'D+', 'C-', 'C', 'C+']
# Leaves room for the roster within Telegram's 4096 characters.
ANNOUNCEMENT_MAX_LENGTH = 1500

LEVEL_RANK = {level: idx for idx, level in enumerate(LEVEL_ORDER)}

# ── Shared user snippet ──────────────────────────────────────────────────────

class UserSnippet(BaseModel):
    id: int
    first_name: str
    last_name: str | None = None
    username: str | None = None
    photo_url: str | None = None
    level: UserLevel
    rating: float
    gender: str | None = None
    club_organizer: bool = False  # labelled as an organizer in every game

    model_config = {'from_attributes': True}


# ── Tournament ───────────────────────────────────────────────────────────────

class TournamentCreate(BaseModel):
    title: str = Field(..., max_length=200)
    description: str | None = Field(None, max_length=2000)
    format: TournamentFormat
    date: str           # YYYY-MM-DD
    start_time: str     # HH:MM
    venue_name: str = Field(..., max_length=200)
    courts_count: int = Field(1, ge=1, le=50)
    min_level: UserLevel = UserLevel.d_minus
    max_level: UserLevel = UserLevel.c_plus
    format_settings: dict | None = None

    @field_validator('start_time')
    @classmethod
    def normalise_time(cls, v: str) -> str:
        if len(v) == 5:
            return v + ':00'
        return v

    @model_validator(mode='after')
    def validate_format_settings(self):
        settings = self.format_settings or {}

        def _require_required_int(key: str, minimum: int, maximum: int) -> int:
            raw = settings.get(key)
            if raw is None:
                raise ValueError(f'{key} is required')
            try:
                value = int(raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f'{key} must be a number') from exc
            if value < minimum or value > maximum:
                raise ValueError(f'{key} must be between {minimum} and {maximum}')
            settings[key] = value
            return value

        def _require_int(key: str, minimum: int, maximum: int, default: int) -> int:
            raw = settings.get(key)
            if raw is None:
                value = default
                settings[key] = value
                return value
            try:
                value = int(raw)
            except (ValueError, TypeError) as exc:
                raise ValueError(f'{key} must be a number') from exc
            if value < minimum or value > maximum:
                raise ValueError(f'{key} must be between {minimum} and {maximum}')
            return value

        # The organizer's own announcement text; blank means the standard one.
        announcement = settings.get('announcement_text')
        if announcement is not None:
            if not isinstance(announcement, str) or len(announcement.strip()) > ANNOUNCEMENT_MAX_LENGTH:
                raise ValueError(
                    f'announcement_text must be a text of up to {ANNOUNCEMENT_MAX_LENGTH} characters'
                )
            settings['announcement_text'] = announcement.strip()

        image = settings.get('announcement_image')
        if image and not (isinstance(image, str) and re.fullmatch(r'[0-9a-f]{32}', image)):
            raise ValueError('announcement_image must be the token of an uploaded picture')

        _require_required_int('participation_price_aed', 1, 100_000)
        link = settings.get('payment_link')
        if link is not None:
            link = link.strip() if isinstance(link, str) else link
            if link and not is_payment_link(link):
                raise ValueError('payment_link must be a https link to ziina.com')
            settings['payment_link'] = link
        if settings.get('ziina_account') is not None:
            _require_required_int('ziina_account', 1, 2)
        if settings.get('refund_deadline_hours') is not None:
            _require_required_int('refund_deadline_hours', 0, 168)

        if self.format == TournamentFormat.americano:
            _require_int('points_per_match', 8, 40, 24)
            _require_int('rounds', 1, 20, 6)
            _require_int('match_duration_minutes', 10, 60, 20)
        elif self.format == TournamentFormat.mexicano:
            _require_int('rounds', 2, 30, 6)
            _require_int('round_duration_minutes', 5, 45, 15)
            _require_int('rest_between_rounds_minutes', 0, 20, 3)
        elif self.format == TournamentFormat.king_of_court:
            _require_int('rounds', 3, 40, 8)
            _require_int('round_duration_minutes', 5, 30, 10)
            _require_int('points_to_win_round', 1, 21, 11)
        elif self.format in (TournamentFormat.doubles_matches, TournamentFormat.round_robin, TournamentFormat.social_games):
            _require_int('match_duration_minutes', 20, 180, 90)
            _require_int('sets_to_win', 1, 3, 2)
        elif self.format == TournamentFormat.single_elimination:
            _require_int('match_duration_minutes', 20, 180, 90)

        if LEVEL_RANK[self.min_level.value] > LEVEL_RANK[self.max_level.value]:
            raise ValueError('min_level must be less than or equal to max_level')

        self.format_settings = settings

        return self


class AnnouncementTextResponse(BaseModel):
    text: str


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
    court_numbers: list[int] | None = None
    min_level: UserLevel = UserLevel.d_minus
    max_level: UserLevel = UserLevel.c_plus
    format_settings: dict = Field(default_factory=dict)
    # Where players pay for this game, sending the bot a receipt. None: in the app or in cash.
    payment_link: str | None = None
    # Paid players who leave later than this get no money back.
    refund_deadline_hours: int = 0
    refund_until: datetime | None = None
    level_groups: list['LevelGroupResponse'] = []
    max_participants: int
    entry_code: str
    # The game has a post in the community chat.
    announced: bool = False
    organizer: UserSnippet
    participant_count: int = 0
    waitlist_count: int = 0
    participants: list['ParticipantResponse'] = []
    created_at: datetime
    completed_at: datetime | None = None
    champion_user_ids: list[int] | None = None

    model_config = {'from_attributes': True}


# ── Level groups ─────────────────────────────────────────────────────────────

class LevelGroupResponse(BaseModel):
    no: int
    name: str
    format: TournamentFormat
    court_numbers: list[int]
    rounds: int | None = None


class LevelGroupInput(BaseModel):
    name: str = Field('', max_length=100)
    format: TournamentFormat
    court_numbers: list[int] = Field(..., max_length=50)
    rounds: int | None = None
    user_ids: list[int] = []

    @field_validator('court_numbers')
    @classmethod
    def check_court_numbers(cls, v: list[int]) -> list[int]:
        if not all(1 <= x <= 99 for x in v):
            raise ValueError('court_numbers must be between 1 and 99')
        return v


class TournamentSetupRequest(BaseModel):
    """Whole setup of the organizer's start screen; replaces the previous one."""
    groups: list[LevelGroupInput] = []          # empty = not split
    pairs: list[tuple[int, int]] = []           # fixed pairs chosen by hand (user ids)


# ── Participant ──────────────────────────────────────────────────────────────

class ParticipantResponse(BaseModel):
    id: int
    user: UserSnippet
    partner: UserSnippet | None = None
    seed: int | None = None
    group_no: int | None = None
    status: str = 'confirmed'
    paid: bool | None = None  # True/False when tournament has price; None otherwise
    pays_cash: bool = False  # chose cash on site in a game with a payment link
    payment_review: bool = False  # paid by the link, an admin has yet to confirm

    model_config = {'from_attributes': True}


# ── Match ────────────────────────────────────────────────────────────────────

class MatchResponse(BaseModel):
    id: int
    round: int
    match_number: int
    group_no: int | None = None
    court_number: int | None = None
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
    is_walkover: bool = False

    model_config = {'from_attributes': True}


class ScoreEntryRequest(BaseModel):
    score_entry: Literal['participants', 'organizer']


class SubmitScoreRequest(BaseModel):
    score_team1: str = Field(..., max_length=100)
    score_team2: str = Field(..., max_length=100)
    winner_team: int | None    # 1 or 2; null = a draw (Americano and Mexicano)
    #: With a corrected result: draw the newest round again (nothing played in it yet).
    redraw_next: bool = False

    @field_validator('winner_team')
    @classmethod
    def check_winner(cls, v: int | None) -> int | None:
        if v not in (1, 2, None):
            raise ValueError('winner_team must be 1, 2 or null')
        return v


class AddRoundRequest(BaseModel):
    """Body for POST /tournaments/{id}/add-round."""
    total: int = Field(ge=2, description='How many rounds there will be with the new one')
    group_no: int | None = None


class RepeatRoundRequest(BaseModel):
    """Body for POST /tournaments/{id}/repeat-round."""
    round: int = Field(ge=1)
    last_round: int = Field(ge=1, description='The last round the organizer saw')
    group_no: int | None = None


class LineupMatchInput(BaseModel):
    id: int
    court_number: int | None = None
    team1: tuple[int, int]
    team2: tuple[int, int]


class SetLineupRequest(BaseModel):
    """Body for PUT /tournaments/{id}/rounds/{round}/lineup: the whole round (of one level group)."""
    group_no: int | None = None
    matches: list[LineupMatchInput] = Field(min_length=1, max_length=100)
    drop_score_ids: list[int] = Field(
        default_factory=list,
        max_length=100,
        description='Matches whose result the organizer agreed to erase',
    )


class StartTournamentRequest(BaseModel):
    """Optional body for POST /tournaments/{id}/start."""
    court_numbers: list[int] | None = Field(
        None,
        description='Court numbers at venue (e.g. [1,2,3] or [2,4,5]). Must match courts_count.',
    )

    @field_validator('court_numbers')
    @classmethod
    def validate_court_numbers(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        if not v:
            return None
        if not all(isinstance(x, int) and 1 <= x <= 99 for x in v):
            raise ValueError('court_numbers must be integers between 1 and 99')
        if len(v) != len(set(v)):
            raise ValueError('court_numbers must be unique')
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


class ManualParticipantAddRequest(BaseModel):
    user_id: int | None = None  # a player already in the app
    username: str | None = Field(None, max_length=100)
    name: str | None = Field(None, max_length=200)
    level: str | None = None

    @field_validator('level')
    @classmethod
    def normalize_level(cls, value: str | None) -> str | None:
        if value is None:
            return None
        v = value.strip().upper()
        if v in ('D-', 'D', 'D+', 'C-', 'C', 'C+'):
            return v
        return None

    @field_validator('username')
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lstrip('@').lower()
        return normalized or None

    @field_validator('name')
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode='after')
    def validate_payload(self):
        if self.user_id is None and not self.username and not self.name:
            raise ValueError('Provide user_id, username or name')
        return self


# ── Leaderboard ──────────────────────────────────────────────────────────────

class LeaderboardEntry(BaseModel):
    rank: int           # inside the level group when the tournament is split
    group_no: int | None = None
    user: UserSnippet
    partner: UserSnippet | None = None
    wins: int
    losses: int
    points: float       # format-specific tournament points (KoC has 0.5 half-points)
    sets_won: int
    sets_lost: int
    set_diff: int


class TournamentDetailResponse(TournamentResponse):
    # What the reader pays: less than the game's price if they have a discount.
    my_price_aed: int | None = None
    participants: list[ParticipantResponse] = []
    matches: list[MatchResponse] = []
    leaderboard: list[LeaderboardEntry] = []
