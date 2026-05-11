#!/usr/bin/env python3
"""Run a synthetic tournament end-to-end against a live backend.

Spins up an organizer + N bot participants via the admin-tools API,
starts the tournament, then submits randomised scores for every
scheduled match until the bracket is exhausted. Useful for smoke-testing
the full tournament lifecycle (especially partner rotation and
leaderboard accounting) without driving the Telegram WebApp.

Example
-------
    BASE_URL=http://127.0.0.1:8001 SECRET=test \\
        python apps/backend/scripts/play_tournament.py \\
            --format americano --players 8 --courts 2 --rounds 3
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
from typing import Any

import httpx


def _http() -> httpx.Client:
    base = os.environ.get("BASE_URL", "http://127.0.0.1:8001")
    secret = os.environ.get("SECRET", "test")
    return httpx.Client(
        base_url=base.rstrip("/"),
        headers={"X-Admin-Secret": secret, "Content-Type": "application/json"},
        timeout=20.0,
    )


def _ensure_user(client: httpx.Client, telegram_id: int, name: str, *, role: str = "user") -> int:
    r = client.post("/api/v1/admin-tools/users/ensure", json={
        "telegram_id": telegram_id, "first_name": name, "role": role,
    })
    r.raise_for_status()
    return r.json()["id"]


def _create(client: httpx.Client, **kwargs: Any) -> int:
    r = client.post("/api/v1/admin-tools/tournaments", json=kwargs)
    r.raise_for_status()
    return r.json()["id"]


def _start(client: httpx.Client, tid: int) -> dict:
    r = client.post(f"/api/v1/admin-tools/tournaments/{tid}/start")
    r.raise_for_status()
    return r.json()


def _details(client: httpx.Client, tid: int) -> dict:
    r = client.get(f"/api/v1/admin-tools/tournaments/{tid}")
    r.raise_for_status()
    return r.json()


def _submit(client: httpx.Client, match_id: int, *, score_team1: str, score_team2: str, winner_team: int) -> None:
    r = client.post(
        f"/api/v1/admin-tools/matches/{match_id}/score",
        json={"score_team1": score_team1, "score_team2": score_team2, "winner_team": winner_team},
    )
    r.raise_for_status()


def _walkover(client: httpx.Client, match_id: int, *, winner_team: int) -> None:
    r = client.post(
        f"/api/v1/admin-tools/matches/{match_id}/walkover",
        json={"winner_team": winner_team},
    )
    r.raise_for_status()


def _random_score(target: int) -> tuple[str, str, int]:
    """Return (score_team1, score_team2, winner_team)."""
    winner = random.choice([1, 2])
    loser = random.randint(max(2, target // 4), target - 1)
    if winner == 1:
        return f"{target}-{loser}", f"{loser}-{target}", 1
    return f"{loser}-{target}", f"{target}-{loser}", 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", required=True, help="tournament format (americano, mexicano, ...)")
    ap.add_argument("--players", type=int, required=True)
    ap.add_argument("--courts", type=int, default=2)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--target-games", type=int, default=21)
    ap.add_argument("--walkovers", type=int, default=0,
                    help="number of matches to resolve as walkover instead of scoring")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    with _http() as c:
        # 1) organizer
        org_tg = 9_900_001
        org_id = _ensure_user(c, org_tg, "PlayBotOrg", role="admin")
        print(f"organizer user_id={org_id} telegram_id={org_tg}", flush=True)

        # 2) create tournament with format-specific settings
        settings: dict[str, int] = {
            "rounds": args.rounds,
            "target_games": args.target_games,
        }
        title = f"{args.format}-{int(time.time())}"
        tid = _create(c,
                      title=title, format=args.format,
                      date="2026-05-12", start_time="10:00",
                      courts_count=args.courts,
                      max_participants=args.players,
                      organizer_telegram_id=org_tg,
                      fill_with_bots=args.players - 1,
                      format_settings=settings)
        print(f"created tournament id={tid} title={title!r}", flush=True)

        # 3) start
        res = _start(c, tid)
        print(f"started: status={res.get('status')} matches={res.get('matches')}", flush=True)

        # 4) drain scheduled matches
        played = walked = 0
        target = args.target_games
        wo_left = max(0, args.walkovers)
        # Bounded loop — never spin more than 50 times even if something
        # is off; for Mexicano/KoC new matches appear after rounds finish.
        for _ in range(50):
            d = _details(c, tid)
            scheduled = [m for m in d["matches"] if m["status"] == "scheduled"]
            if not scheduled:
                if d["status"] == "completed":
                    break
                # Tournament is active but no scheduled matches — likely
                # waiting on round advance (Mexicano / KoC). For now we
                # just exit; phases 2-3 will exercise that path.
                break
            for m in scheduled:
                if wo_left > 0:
                    winner = random.choice([1, 2])
                    _walkover(c, m["id"], winner_team=winner)
                    walked += 1
                    wo_left -= 1
                    continue
                s1, s2, w = _random_score(target)
                _submit(c, m["id"], score_team1=s1, score_team2=s2, winner_team=w)
                played += 1

        d = _details(c, tid)
        print(f"\nresult: status={d['status']} matches_played={played} walkovers={walked}", flush=True)
        if d.get("champion_user_ids"):
            print(f"champion: {d['champion_user_ids']}", flush=True)

        # Round-by-round summary for solo formats
        rounds = sorted({m["round"] for m in d["matches"]})
        print("\nrounds:")
        for r in rounds:
            rm = [m for m in d["matches"] if m["round"] == r]
            print(f"  R{r}: {len(rm)} match(es)")
            for m in rm:
                t1 = f"{m['team1_player1']['first_name']}+{m['team1_player2']['first_name']}" if m['team1_player1'] and m['team1_player2'] else "?"
                t2 = f"{m['team2_player1']['first_name']}+{m['team2_player2']['first_name']}" if m['team2_player1'] and m['team2_player2'] else "?"
                tag = "WO" if m["is_walkover"] else ""
                print(f"    [{m['status']}{tag}] {t1} {m.get('score_team1') or '?'} : {m.get('score_team2') or '?'} {t2} → winner team {m['winner_team']}")

        # 5) leaderboard via admin-tools (no Telegram auth needed)
        r = c.get(f"/api/v1/admin-tools/tournaments/{tid}/leaderboard")
        r.raise_for_status()
        lb = r.json()
        if lb:
            print("\nLeaderboard:")
            for e in lb:
                print(f"  #{e['rank']:>2}: {e['first_name']:<14} pts={e['points']:<4} W{e['wins']}/L{e['losses']} setsΔ={e['sets_won']-e['sets_lost']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
