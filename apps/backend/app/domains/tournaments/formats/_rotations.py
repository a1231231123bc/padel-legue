"""Partner-rotation algorithms used by Americano / Mexicano / King of Court.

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
) -> list[list[tuple[int, int, int, int]]]:
    """Greedy partner-rotation schedule.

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

    schedule: list[list[tuple[int, int, int, int]]] = []

    for _ in range(rounds):
        # Players who haven't played fewest rounds get priority — keeps
        # bye distribution fair.
        priority = sorted(
            player_ids,
            key=lambda p: (-bye_count[p], random.random()),
        )
        bye_count_this_round = dict.fromkeys(player_ids, 1)  # 1 = bye unless picked

        # Only as many players as there are seats take part in this round;
        # the rest (those who have sat out the least) get the bye.
        available = list(priority[: matches_per_round * 4])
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
