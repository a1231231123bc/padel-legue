"""Match score parsing and validation.

A score is stored per team as a comma-separated list of ``won-lost`` pairs,
one per set (``"6-4, 7-5"`` for team 1 and the mirror ``"4-6, 5-7"`` for
team 2). Point-based formats (Americano, Mexicano, King of Court) use a
single pair (``"21-15"`` / ``"15-21"``). The leaderboard and the rating both
read the left number of every pair, so anything that does not parse would
silently count as zero — this module rejects such input instead.
"""

from __future__ import annotations

import re

_PAIR_RE = re.compile(r"^\s*(\d{1,3})\s*[-:–—]\s*(\d{1,3})\s*$")
_NUMBER_RE = re.compile(r"^\s*(\d{1,3})\s*$")
_MAX_SETS = 5

FORMAT_HINT = "Счёт нужно ввести как «6-4, 7-5» или числом очков, например 21 и 15"


def _parse_pairs(raw: str) -> list[tuple[int, int]] | None:
    """``'6-4, 7:5'`` → ``[(6, 4), (7, 5)]``; ``None`` when it is not a pair list."""
    parts = [p for p in re.split(r"[,;]", raw) if p.strip()]
    if len(parts) == 1 and not _PAIR_RE.match(parts[0]):
        # "6-4 7-5" — sets separated by spaces only
        parts = parts[0].split()
    pairs: list[tuple[int, int]] = []
    for part in parts:
        m = _PAIR_RE.match(part)
        if not m:
            return None
        pairs.append((int(m.group(1)), int(m.group(2))))
    return pairs or None


def parse_pairs(score: str | None) -> list[tuple[int, int]]:
    """Lenient reader for already stored scores (empty list when unusable)."""
    if not score:
        return []
    return _parse_pairs(score) or []


def format_pairs(pairs: list[tuple[int, int]]) -> str:
    return ", ".join(f"{a}-{b}" for a, b in pairs)


def normalize_score(
    score_team1: str,
    score_team2: str,
    winner_team: int,
    *,
    per_game: bool,
) -> tuple[str, str]:
    """Validate what the organiser typed and return the canonical pair of
    strings to store. Raises ``ValueError`` with a message for the user.

    Accepted input:
      * two plain numbers — ``"21"`` and ``"15"``;
      * set lists — ``"6-4, 7-5"`` and its mirror ``"4-6, 5-7"`` (the second
        field may be left empty, it is derived from the first).

    ``per_game`` formats decide the winner by total points; the others by
    sets won. The chosen ``winner_team`` must not contradict the score.
    """
    s1 = (score_team1 or "").strip()
    s2 = (score_team2 or "").strip()

    n1, n2 = _NUMBER_RE.match(s1), _NUMBER_RE.match(s2)
    if n1 and n2:
        pairs = [(int(n1.group(1)), int(n2.group(1)))]
    else:
        parsed1 = _parse_pairs(s1) if s1 else None
        if parsed1 is None:
            raise ValueError(FORMAT_HINT)
        if s2:
            parsed2 = _parse_pairs(s2)
            if parsed2 is None:
                raise ValueError(FORMAT_HINT)
            if parsed2 != [(b, a) for a, b in parsed1]:
                raise ValueError(
                    "Счёт команд не совпадает: у второй команды должен быть "
                    f"зеркальный счёт ({format_pairs([(b, a) for a, b in parsed1])})"
                )
        pairs = parsed1

    if len(pairs) > _MAX_SETS:
        raise ValueError(f"В счёте не может быть больше {_MAX_SETS} сетов")
    if all(a == 0 and b == 0 for a, b in pairs):
        raise ValueError("Счёт 0-0 нельзя сохранить — укажите результат матча")

    total1 = sum(a for a, _ in pairs)
    total2 = sum(b for _, b in pairs)
    sets1 = sum(1 for a, b in pairs if a > b)
    sets2 = sum(1 for a, b in pairs if b > a)

    if per_game or sets1 == sets2:
        lead1, lead2 = total1, total2
    else:
        lead1, lead2 = sets1, sets2
    if lead1 != lead2:
        by_score = 1 if lead1 > lead2 else 2
        if by_score != winner_team:
            raise ValueError("Победитель не соответствует счёту — проверьте, кто выиграл")

    return format_pairs(pairs), format_pairs([(b, a) for a, b in pairs])
