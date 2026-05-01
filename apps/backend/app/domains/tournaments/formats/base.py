"""Format strategy contract."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tournament import Tournament, TournamentParticipant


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


def _int(d: dict, key: str, default: int) -> int:
    """Safe int extraction shared across format strategies."""
    try:
        return int(d.get(key, default))
    except (TypeError, ValueError):
        return default


def participation_price(d: dict) -> int:
    return _int(d, "participation_price_aed", 0)
