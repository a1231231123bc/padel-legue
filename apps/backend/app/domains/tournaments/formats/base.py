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
    # Neutral key is canonical since the 2026-07 de-AED rename. Fall back to
    # the legacy ``participation_price_aed`` so tournaments created before the
    # rename (and older clients) still resolve their price.
    return _int(d, "participation_price", 0) or _int(d, "participation_price_aed", 0)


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


class RoundLadderFormatMixin:
    """Build the next round only after every match in the current round
    is completed. Used by Mexicano / King of Court / Escalera where the
    next pairings depend on the standings after the round finishes.

    Subclasses must implement :meth:`build_next_round`. The mixin
    enforces:

    * Idempotency — won't re-generate a round that already exists.
    * Round cap — stops once ``format_settings.rounds`` rounds have
      been played; the repository's "all matches done → completed"
      sweep handles the final transition.
    """

    DEFAULT_ROUNDS = 6

    def max_rounds(self, tournament) -> int:
        try:
            return int((tournament.format_settings or {}).get("rounds", self.DEFAULT_ROUNDS))
        except (TypeError, ValueError):
            return self.DEFAULT_ROUNDS

    async def on_match_completed(self, db, *, tournament, completed_match):
        from app.models.tournament import MatchStatus

        completed_round = completed_match.round
        round_matches = [m for m in tournament.matches if m.round == completed_round]
        if any(m.status != MatchStatus.completed for m in round_matches):
            return None  # still waiting on other matches in this round

        if completed_round >= self.max_rounds(tournament):
            return None  # repo._maybe_complete_tournament finalises the tournament

        next_round = completed_round + 1
        if any(m.round == next_round for m in tournament.matches):
            return None  # already generated

        await self.build_next_round(
            db, tournament=tournament, completed_round=completed_round
        )
        return None

    async def build_next_round(self, db, *, tournament, completed_round) -> None:
        raise NotImplementedError
