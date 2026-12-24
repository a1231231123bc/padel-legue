"""Mixed pairs (one woman + one man per team).

Enabled per tournament with ``format_settings.mixed_pairs = true``. Player
gender comes from ``users.gender`` ('female' / 'male'). Every helper here
is only called when the setting is on, so other tournaments are untouched.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Iterable

FEMALE = "female"
MALE = "male"
GENDERS = (FEMALE, MALE)


def is_mixed(tournament) -> bool:
    return bool((tournament.format_settings or {}).get("mixed_pairs"))


def genders_of(participants: Iterable) -> dict[int, str | None]:
    return {
        p.user_id: (p.user.gender if getattr(p, "user", None) is not None else None)
        for p in participants
    }


def split_by_gender(ordered_ids: list[int], genders: dict[int, str | None]) -> tuple[list[int], list[int]]:
    women = [pid for pid in ordered_ids if genders.get(pid) == FEMALE]
    men = [pid for pid in ordered_ids if genders.get(pid) == MALE]
    return women, men


def mixed_pairs_random(women: list[int], men: list[int]) -> list[tuple[int, int]]:
    """Random fixed teams, each woman + man (round-robin, elimination)."""
    w = women.copy()
    m = men.copy()
    random.shuffle(w)
    random.shuffle(m)
    return list(zip(w, m, strict=False))


def mixed_americano_rotation(
    women: list[int],
    men: list[int],
    *,
    rounds: int,
    courts: int,
    history: list[list[tuple[int, int, int, int]]] | None = None,
) -> list[list[tuple[int, int, int, int]]]:
    """Americano rotation where every team is woman + man.

    Each match is ``(w1, m1, w2, m2)`` → team1 = w1+m1, team2 = w2+m2.
    Greedy: avoid repeated partners first, then repeated opponents; byes
    rotate fairly inside each gender. ``history`` holds rounds already drawn.
    """
    per_round = min(courts, len(women) // 2, len(men) // 2)
    if per_round <= 0 or rounds <= 0:
        return []

    partner: dict[tuple[int, int], int] = {}
    opp: dict[tuple[int, int], int] = {}
    byes = {pid: 0 for pid in women + men}

    def key(a: int, b: int) -> tuple[int, int]:
        return (min(a, b), max(a, b))

    for past_round in history or []:
        on_court = {p for match in past_round for p in match}
        for pid in byes:
            byes[pid] += pid not in on_court
        for a, b, c, d in past_round:
            for pair in ((a, b), (c, d)):
                partner[key(*pair)] = partner.get(key(*pair), 0) + 1
            for pair in ((a, c), (a, d), (b, c), (b, d)):
                opp[key(*pair)] = opp.get(key(*pair), 0) + 1

    schedule: list[list[tuple[int, int, int, int]]] = []
    for _ in range(rounds):
        w_left = sorted(women, key=lambda p: (-byes[p], random.random()))
        m_left = sorted(men, key=lambda p: (-byes[p], random.random()))
        if history:  # an extra round: whoever sat out most plays
            w_left, m_left = w_left[: per_round * 2], m_left[: per_round * 2]
        played: set[int] = set()
        round_matches: list[tuple[int, int, int, int]] = []
        for _court in range(per_round):
            w_win = w_left[: min(4, len(w_left))]
            m_win = m_left[: min(4, len(m_left))]
            best: tuple[int, int, int, int] | None = None
            best_score = float("inf")
            for w1, w2 in itertools.combinations(w_win, 2):
                for m1, m2 in itertools.permutations(m_win, 2):
                    score = (
                        (partner.get(key(w1, m1), 0) + partner.get(key(w2, m2), 0)) * 10
                        + opp.get(key(w1, w2), 0) + opp.get(key(m1, m2), 0)
                        + opp.get(key(w1, m2), 0) + opp.get(key(w2, m1), 0)
                    )
                    if score < best_score:
                        best_score = score
                        best = (w1, m1, w2, m2)
            if best is None:
                break
            w1, m1, w2, m2 = best
            round_matches.append(best)
            for x in best:
                played.add(x)
            w_left = [p for p in w_left if p not in (w1, w2)]
            m_left = [p for p in m_left if p not in (m1, m2)]
            partner[key(w1, m1)] = partner.get(key(w1, m1), 0) + 1
            partner[key(w2, m2)] = partner.get(key(w2, m2), 0) + 1
            for a, b in ((w1, w2), (m1, m2), (w1, m2), (w2, m1)):
                opp[key(a, b)] = opp.get(key(a, b), 0) + 1
        for pid in byes:
            if pid not in played:
                byes[pid] += 1
        schedule.append(round_matches)
    return schedule


def mixed_ladder_order(ordered_ids: list[int], genders: dict[int, str | None]) -> list[int]:
    """Re-order a ranked list into groups of 4 = 2 women + 2 men.

    Group i takes the i-th best two women and two men; callers pair inside
    a group with :func:`mixed_quad`. Leftovers (unequal counts) go last and
    sit out.
    """
    women, men = split_by_gender(ordered_ids, genders)
    out: list[int] = []
    groups = min(len(women), len(men)) // 2
    for i in range(groups):
        out.extend([women[2 * i], women[2 * i + 1], men[2 * i], men[2 * i + 1]])
    used = set(out)
    out.extend(pid for pid in ordered_ids if pid not in used)
    return out


def mixed_quad(group: list[int], genders: dict[int, str | None]) -> tuple[int, int, int, int] | None:
    """Pair 4 ranked players as woman+man teams, balancing strength.

    Best woman plays with the weaker man and vice versa. Returns None if
    the group is not 2 women + 2 men (caller falls back to its usual rule).
    """
    women = [p for p in group if genders.get(p) == FEMALE]
    men = [p for p in group if genders.get(p) == MALE]
    if len(women) != 2 or len(men) != 2:
        return None
    return (women[0], men[1], women[1], men[0])
