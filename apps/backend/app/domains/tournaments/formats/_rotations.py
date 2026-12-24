"""Partner-rotation algorithms used by Americano / Mexicano / King of Court,
and the schedule of fixed pairs (:func:`fixed_pair_rounds`).

Americano calls for a round-robin where partners change every round and
each player meets as many different partners and opponents as possible.
This is the "social golfer" problem — NP-hard in general — so we use a
greedy heuristic that's good enough in practice for the typical 8-24
player tournament.

Per the rules doc:
  * N must be a multiple of 4 ideally — every player plays every round.
  * If N is not a multiple of 4, the surplus players ``bye`` each round;
    leaderboard later credits them the round's average score.
"""

from __future__ import annotations

import itertools
import random


def americano_rotation(
    player_ids: list[int],
    *,
    rounds: int,
    courts: int,
    history: list[list[tuple[int, int, int, int]]] | None = None,
) -> list[list[tuple[int, int, int, int]]]:
    """Greedy partner-rotation schedule.

    ``history`` holds rounds already drawn: the new ones avoid the same
    partners and opponents and let those who sat out play first.

    Returns a list of rounds; each round is a list of matches; each
    match is ``(team1_p1, team1_p2, team2_p1, team2_p2)``.

    The number of matches per round is capped by ``min(courts, N//4)``.
    Players left over each round are byes — caller can read them by
    diffing ``player_ids`` against the players appearing in the round.
    """
    n = len(player_ids)
    if n < 4 or rounds <= 0 or courts <= 0:
        return []

    matches_per_round = min(courts, n // 4)
    if matches_per_round == 0:
        return []

    # Conflict matrices — keyed by the player IDs directly.
    partner_count: dict[tuple[int, int], int] = {}
    opponent_count: dict[tuple[int, int], int] = {}
    bye_count: dict[int, int] = {pid: 0 for pid in player_ids}

    def pc(a: int, b: int) -> int:
        return partner_count.get((min(a, b), max(a, b)), 0)

    def oc(a: int, b: int) -> int:
        return opponent_count.get((min(a, b), max(a, b)), 0)

    def bump_partner(a: int, b: int) -> None:
        k = (min(a, b), max(a, b))
        partner_count[k] = partner_count.get(k, 0) + 1

    def bump_opponent(a: int, b: int) -> None:
        k = (min(a, b), max(a, b))
        opponent_count[k] = opponent_count.get(k, 0) + 1

    for past_round in history or []:
        on_court = {p for match in past_round for p in match}
        for pid in bye_count:
            bye_count[pid] += pid not in on_court
        for a, b, c, d in past_round:
            bump_partner(a, b)
            bump_partner(c, d)
            for x in (a, b):
                for y in (c, d):
                    bump_opponent(x, y)

    schedule: list[list[tuple[int, int, int, int]]] = []

    for _ in range(rounds):
        # Players who haven't played fewest rounds get priority — keeps
        # bye distribution fair.
        priority = sorted(
            player_ids,
            key=lambda p: (-bye_count[p], random.random()),
        )
        bye_count_this_round = dict.fromkeys(player_ids, 1)  # 1 = bye unless picked

        available = list(priority)
        if history:
            # A single extra round has no later one to even things out:
            # whoever sat out most plays, whatever the repeats.
            available = available[: matches_per_round * 4]
        round_matches: list[tuple[int, int, int, int]] = []

        for _court in range(matches_per_round):
            if len(available) < 4:
                break
            # Consider the first ~8 highest-priority candidates so the
            # combinatorial search stays cheap.
            window = available[: min(8, len(available))]
            best_quad: tuple[int, int, int, int] | None = None
            best_score = float("inf")
            for quad in itertools.combinations(window, 4):
                # Three ways to split four players into two teams.
                for split in ((0, 1, 2, 3), (0, 2, 1, 3), (0, 3, 1, 2)):
                    a, b, c, d = (
                        quad[split[0]],
                        quad[split[1]],
                        quad[split[2]],
                        quad[split[3]],
                    )
                    score = (
                        (pc(a, b) + pc(c, d)) * 10
                        + oc(a, c) + oc(a, d) + oc(b, c) + oc(b, d)
                    )
                    if score < best_score:
                        best_score = score
                        best_quad = (a, b, c, d)
            if best_quad is None:
                best_quad = tuple(available[:4])  # type: ignore[assignment]

            a, b, c, d = best_quad
            round_matches.append(best_quad)
            for x in best_quad:
                available.remove(x)
                bye_count_this_round[x] = 0

            bump_partner(a, b)
            bump_partner(c, d)
            for x in (a, b):
                for y in (c, d):
                    bump_opponent(x, y)

        # Accumulate bye counts for fairness on the next round
        for pid, was_bye in bye_count_this_round.items():
            bye_count[pid] += was_bye

        schedule.append(round_matches)

    return schedule


def fixed_pair_rounds(pairs: int, courts: int) -> list[list[tuple[int, int]]]:
    """Every pair meets every other pair once, no pair on two courts at a time.

    Returns rounds of ``(pair_index, pair_index)``, at most ``courts`` each.
    """
    # Circle method; None is a day off when the number of pairs is odd.
    ring: list[int | None] = list(range(pairs))
    if pairs % 2:
        ring.append(None)
    size = len(ring)
    circle: list[list[tuple[int, int]]] = []
    for _ in range(size - 1):
        circle.append([
            (a, b)
            for a, b in ((ring[i], ring[size - 1 - i]) for i in range(size // 2))
            if a is not None and b is not None
        ])
        ring = [ring[0], ring[-1], *ring[1:-1]]
    if courts >= pairs // 2:
        return circle

    # Fewer courts than matches in a full round: let the pairs that have
    # played least and rested longest go first.
    left = [m for r in circle for m in r]
    played = [0] * pairs
    last = [-1] * pairs
    rounds: list[list[tuple[int, int]]] = []
    while left:
        busy: set[int] = set()
        current: list[tuple[int, int]] = []
        while len(current) < courts:
            free = [m for m in left if not busy & set(m)]
            if not free:
                break
            a, b = pick = min(free, key=lambda m: (played[m[0]] + played[m[1]], last[m[0]] + last[m[1]]))
            left.remove(pick)
            current.append(pick)
            busy |= {a, b}
        for m in current:
            for pair in m:
                played[pair] += 1
                last[pair] = len(rounds)
        rounds.append(current)
    return rounds
