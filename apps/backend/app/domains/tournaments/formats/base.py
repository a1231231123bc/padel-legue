"""Format strategy contract."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tournament import Tournament, TournamentMatch, TournamentParticipant


@runtime_checkable
class TournamentFormatStrategy(Protocol):
    """One implementation per tournament format.

    Implementations must be stateless — share singletons across requests.
    """

    #: Whether this format pairs players into fixed teams before scheduling.
    needs_partners: bool

    def normalize_settings(self, raw: dict) -> dict:
        """Validate and fill defaults for ``tournament.format_settings``."""
        ...

    async def generate_matches(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        teams: list[tuple[int, int]],
        participants: list[TournamentParticipant],
        court_numbers: list[int],
    ) -> None:
        """Insert TournamentMatch rows for the first scheduled round(s).

        ``teams`` is empty for formats where ``needs_partners`` is False
        (the strategy then derives pairings from ``participants``).
        """
        ...

    async def on_match_completed(
        self,
        db: AsyncSession,
        *,
        tournament: Tournament,
        completed_match: TournamentMatch,
    ) -> list[int] | None:
        """Hook fired after a match transitions to ``completed``.

        Implementations may insert next-round matches (bracket advance),
        rebalance (social games), or do nothing (round-robin family).

        Returns the champion's user-ids list when the tournament has just
        been won, otherwise ``None``. The repository persists this onto
        ``tournament.champion_user_ids`` and flips status to ``completed``.
        """
        ...


def _int(d: dict, key: str, default: int) -> int:
    """Safe int extraction shared across format strategies."""
    try:
        return int(d.get(key, default))
    except (TypeError, ValueError):
        return default


def participation_price(d: dict) -> int:
    return _int(d, "participation_price_aed", 0)


class LeagueFormatMixin:
    """Default ``on_match_completed`` for round-robin-family formats.

    These formats generate every match up front; the leaderboard decides
    the winner, not the bracket. Mark the tournament as completed (no
    single champion) once every playable match is done — the repository
    already does this via ``_maybe_complete_tournament`` so we just
    return ``None`` here.
    """

    async def on_match_completed(self, db, *, tournament, completed_match):  # noqa: ARG002
        return None
