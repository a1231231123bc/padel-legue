"""Match score as typed by a person → the stored form.

Each team's score is stored from its own side, by sets: "6-4, 7-5" and
"4-6, 5-7". People also type just their own games ("6" and "4").
"""

from __future__ import annotations

import re

from app.i18n import tr

_SET = re.compile(r"(\d{1,3})\s*[-:–—]\s*(\d{1,3})")


def _sets(score: str) -> list[tuple[int, int]] | None:
    parts = [p.strip() for p in re.split(r"[,;]", score) if p.strip()]
    found = [_SET.fullmatch(p) for p in parts]
    if not parts or not all(found):
        return None
    return [(int(m[1]), int(m[2])) for m in found if m]


def _own_games(score: str) -> list[int] | None:
    parts = [p for p in re.split(r"[,;\s]+", score) if p]
    if not parts or not all(p.isascii() and p.isdigit() and len(p) <= 3 for p in parts):
        return None
    return [int(p) for p in parts]


def normalize_score(score_team1: str, score_team2: str, winner_team: int | None) -> tuple[str, str]:
    """Stored scores of both teams; ``winner_team=None`` is a draw. Raises ``ValueError`` with a text for the
    user when they can't be read, disagree, or name another winner."""
    sets = _sets(score_team1)
    if sets is not None:
        other = _sets(score_team2)
        if other is None or [(b, a) for a, b in other] != sets:
            raise ValueError(tr("Счёт команд не сходится. Введите, например, 6-4 и 4-6 или просто 6 и 4"))
    else:
        first, second = _own_games(score_team1), _own_games(score_team2)
        if first is None or second is None or len(first) != len(second):
            raise ValueError(tr("Не получилось прочитать счёт. Введите, например, 6 и 4 или 6-4 и 4-6"))
        sets = list(zip(first, second))

    lead = sum((a > b) - (a < b) for a, b in sets) or sum(a - b for a, b in sets)
    if lead and winner_team is None:
        raise ValueError(tr("Ничья возможна только при равном счёте"))
    if lead and (1 if lead > 0 else 2) != winner_team:
        raise ValueError(tr("Победитель не совпадает со счётом"))
    return ", ".join(f"{a}-{b}" for a, b in sets), ", ".join(f"{b}-{a}" for a, b in sets)
