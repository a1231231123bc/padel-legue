import enum
import random
import string
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.court import Court
    from app.models.user import User
from app.models.user import UserLevel


def _gen_entry_code() -> str:
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))


class TournamentFormat(str, enum.Enum):
    round_robin = 'round_robin'
    single_elimination = 'single_elimination'
    americano = 'americano'
    mexicano = 'mexicano'
    king_of_court = 'king_of_court'
    doubles_matches = 'doubles_matches'
    social_games = 'social_games'
    escalera = 'escalera'


class TournamentStatus(str, enum.Enum):
    draft = 'draft'
    registration = 'registration'
    active = 'active'
    completed = 'completed'
    cancelled = 'cancelled'


class MatchStatus(str, enum.Enum):
    scheduled = 'scheduled'
    pending_confirmation = 'pending_confirmation'
    completed = 'completed'


class Tournament(Base):
    __tablename__ = 'tournaments'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    organizer_id: Mapped[int] = mapped_column(Integer, ForeignKey('users.id'), nullable=False)
    format: Mapped[TournamentFormat] = mapped_column(
        Enum(TournamentFormat, name='tournamentformat', create_type=False), nullable=False
    )
    status: Mapped[TournamentStatus] = mapped_column(
        Enum(TournamentStatus, name='tournamentstatus', create_type=False),
        nullable=False,
        default=TournamentStatus.draft,
    )
    date: Mapped[str] = mapped_column(String(10), nullable=False)
    start_time: Mapped[str] = mapped_column(String(8), nullable=False)
    venue_name: Mapped[str] = mapped_column(String(200), nullable=False, default='')
    courts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    court_numbers: Mapped[list | None] = mapped_column(JSON, nullable=True)  # e.g. [1, 2, 3] or [2, 4, 5]
    min_level: Mapped[str] = mapped_column(String(4), nullable=False, default=UserLevel.d_minus.value)
    max_level: Mapped[str] = mapped_column(String(4), nullable=False, default=UserLevel.c_plus.value)
    format_settings: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    max_participants: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False, default=_gen_entry_code)
    community_announcement_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Set once the unconfirmed players were listed (see app/services/attendance.py).
    attendance_reported_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Set once the players got the reminder (see app/services/game_reminder.py).
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Champion = winning team after a bracket completes. For team formats it's
    # ``[player_id, partner_id]``; for solo formats (king of court) it's
    # ``[player_id]``. Nullable until the tournament finishes.
    champion_user_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    organizer: Mapped['User'] = relationship('User', back_populates='organized_tournaments')
    participants: Mapped[list['TournamentParticipant']] = relationship(
        'TournamentParticipant', back_populates='tournament', cascade='all, delete-orphan'
    )
    matches: Mapped[list['TournamentMatch']] = relationship(
        'TournamentMatch', back_populates='tournament', cascade='all, delete-orphan'
    )
    # Always loaded: whoever asks for a player's fee must see their discount.
    player_prices: Mapped[list['PlayerPrice']] = relationship(
        'PlayerPrice', lazy='selectin', cascade='all, delete-orphan', passive_deletes=True
    )



class ParticipantStatus(str, enum.Enum):
    confirmed = 'confirmed'
    waitlisted = 'waitlisted'
    invited = 'invited'


class TournamentParticipant(Base):
    __tablename__ = 'tournament_participants'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(Integer, ForeignKey('tournaments.id'), nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('users.id'), nullable=False)
    partner_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)
    seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Level group (see app/domains/tournaments/level_groups.py); NULL = not split.
    group_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=ParticipantStatus.confirmed.value)
    waitlisted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pay_dm_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # Chose cash on site in a game paid by a link. Only an intention: the fee stays due.
    pays_cash: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    attendance_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    attendance_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    tournament: Mapped['Tournament'] = relationship('Tournament', back_populates='participants')
    user: Mapped['User'] = relationship(
        'User', foreign_keys=[user_id], back_populates='tournament_participations'
    )
    partner: Mapped[Optional['User']] = relationship('User', foreign_keys=[partner_id])

    __table_args__ = (
        UniqueConstraint('tournament_id', 'user_id', name='uq_tournament_participant'),
    )


class PlayerPrice(Base):
    """A discount: this player pays their own price for this game.

    Not on the participant row: who leaves too late loses that row but still
    owes the fee, and it is the discounted one.
    """

    __tablename__ = 'player_prices'

    tournament_id: Mapped[int] = mapped_column(
        Integer, ForeignKey('tournaments.id', ondelete='CASCADE'), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # fils, like all fees
    set_by_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TournamentMatch(Base):
    __tablename__ = 'tournament_matches'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(Integer, ForeignKey('tournaments.id'), nullable=False)
    court_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('courts.id'), nullable=True)
    round: Mapped[int] = mapped_column(Integer, nullable=False)
    match_number: Mapped[int] = mapped_column(Integer, nullable=False)
    group_no: Mapped[int | None] = mapped_column(Integer, nullable=True)  # level group
    court_number: Mapped[int | None] = mapped_column(Integer, nullable=True)  # court number at venue (e.g. 1, 2, 4)
    scheduled_time: Mapped[str | None] = mapped_column(String(8), nullable=True)

    team1_player1_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)
    team1_player2_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)
    team2_player1_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)
    team2_player2_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)

    status: Mapped[MatchStatus] = mapped_column(
        Enum(MatchStatus, name='matchstatus', create_type=False),
        nullable=False,
        default=MatchStatus.scheduled,
    )
    score_team1: Mapped[str | None] = mapped_column(String(50), nullable=True)
    score_team2: Mapped[str | None] = mapped_column(String(50), nullable=True)
    winner_team: Mapped[int | None] = mapped_column(Integer, nullable=True)
    submitted_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('users.id'), nullable=True)
    # Match was decided by walkover (one side didn't show up). Counts in the
    # bracket but is excluded from leaderboard sets-won/lost stats.
    is_walkover: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Set when scheduler enqueues a "match in 15 min" reminder (idempotency).
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    tournament: Mapped['Tournament'] = relationship('Tournament', back_populates='matches')
    court: Mapped[Optional['Court']] = relationship('Court')
    team1_player1: Mapped[Optional['User']] = relationship('User', foreign_keys=[team1_player1_id])
    team1_player2: Mapped[Optional['User']] = relationship('User', foreign_keys=[team1_player2_id])
    team2_player1: Mapped[Optional['User']] = relationship('User', foreign_keys=[team2_player1_id])
    team2_player2: Mapped[Optional['User']] = relationship('User', foreign_keys=[team2_player2_id])
    submitted_by: Mapped[Optional['User']] = relationship('User', foreign_keys=[submitted_by_id])
