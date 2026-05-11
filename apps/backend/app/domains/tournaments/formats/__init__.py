"""Tournament format strategies.

Each format declares how to:
  * normalize/validate its ``format_settings`` dict
  * generate matches when the tournament is started

Adding a new format = one file + one entry in the registry. The repository
no longer cares which format is which.
"""

from __future__ import annotations

from app.domains.tournaments.formats.americano import AmericanoFormat
from app.domains.tournaments.formats.base import TournamentFormatStrategy
from app.domains.tournaments.formats.doubles_matches import DoublesMatchesFormat
from app.domains.tournaments.formats.escalera import EscaleraFormat
from app.domains.tournaments.formats.king_of_court import KingOfCourtFormat
from app.domains.tournaments.formats.mexicano import MexicanoFormat
from app.domains.tournaments.formats.round_robin import RoundRobinFormat
from app.domains.tournaments.formats.single_elimination import SingleEliminationFormat
from app.domains.tournaments.formats.social_games import SocialGamesFormat
from app.models.tournament import TournamentFormat

_REGISTRY: dict[TournamentFormat, TournamentFormatStrategy] = {
    TournamentFormat.round_robin: RoundRobinFormat(),
    TournamentFormat.single_elimination: SingleEliminationFormat(),
    TournamentFormat.americano: AmericanoFormat(),
    TournamentFormat.mexicano: MexicanoFormat(),
    TournamentFormat.king_of_court: KingOfCourtFormat(),
    TournamentFormat.doubles_matches: DoublesMatchesFormat(),
    TournamentFormat.social_games: SocialGamesFormat(),
    TournamentFormat.escalera: EscaleraFormat(),
}


def get_format(fmt: TournamentFormat) -> TournamentFormatStrategy:
    strategy = _REGISTRY.get(fmt)
    if strategy is None:
        # Defensive default — keeps old behavior of "fall back to round robin"
        return _REGISTRY[TournamentFormat.round_robin]
    return strategy


__all__ = ["TournamentFormatStrategy", "get_format"]
