"""Rebuild every player's global rating from scratch (sync, for migrations).

Resets ``users.rating`` to the starting value for each player's
self-assessed level, wipes ``rating_changes`` and replays all completed
doubles matches in chronological order through the same Elo step that runs
live (``match_rating_update``). ``games_count`` / ``wins_count`` are left
untouched; afterwards every profile level is set from the rating.
"""

from __future__ import annotations

import sqlalchemy as sa

from app.services.rating import (
    DEFAULT_RATING,
    LEVEL_TO_RATING,
    match_rating_update,
    sync_levels_sql,
)


def rebuild_all_ratings(
    conn,
    start: dict[str, float] | None = None,
    default: float | None = None,
) -> int:
    """Run on a sync connection (e.g. ``op.get_bind()``). Returns matches replayed.

    ``start`` / ``default`` override the level → starting-rating table.
    """
    start = start or LEVEL_TO_RATING
    default = DEFAULT_RATING if default is None else default
    cases = " ".join(f"WHEN '{level}' THEN {float(value)}" for level, value in start.items())
    conn.execute(sa.text(f"UPDATE users SET rating = CASE level {cases} ELSE {float(default)} END"))
    conn.execute(sa.text("DELETE FROM rating_changes"))

    ratings = {uid: float(r) for uid, r in conn.execute(sa.text("SELECT id, rating FROM users"))}
    games: dict[int, int] = {}
    matches = conn.execute(sa.text(
        """
        SELECT m.id, m.team1_player1_id, m.team1_player2_id,
               m.team2_player1_id, m.team2_player2_id,
               m.winner_team, m.score_team1, m.score_team2,
               COALESCE(t.completed_at, t.created_at) AS played_at
        FROM tournament_matches m
        JOIN tournaments t ON t.id = m.tournament_id
        WHERE m.status = 'completed'
          AND NOT COALESCE(m.is_walkover, false)
          AND (m.winner_team IN (1, 2) OR (m.winner_team IS NULL AND m.score_team1 IS NOT NULL))
          AND m.team1_player1_id IS NOT NULL AND m.team1_player2_id IS NOT NULL
          AND m.team2_player1_id IS NOT NULL AND m.team2_player2_id IS NOT NULL
        ORDER BY t.date, t.start_time, t.id, m.round, m.match_number, m.id
        """
    )).all()
    insert = sa.text(
        """
        INSERT INTO rating_changes
            (user_id, match_id, rating_before, rating_after, delta, won, created_at)
        VALUES (:uid, :mid, :before, :after, :delta, :won, :at)
        """
    )
    replayed = 0
    for m in matches:
        t1 = [m.team1_player1_id, m.team1_player2_id]
        t2 = [m.team2_player1_id, m.team2_player2_id]
        if len(set(t1 + t2)) != 4 or any(i not in ratings for i in t1 + t2):
            continue
        new = match_rating_update(
            ratings=ratings, games=games, team1=t1, team2=t2,
            winner_team=m.winner_team,
            score_team1=m.score_team1, score_team2=m.score_team2,
        )
        for uid, after in new.items():
            before = ratings[uid]
            conn.execute(insert, {
                "uid": uid, "mid": m.id, "before": before, "after": after,
                "delta": round(after - before, 4),
                "won": m.winner_team == (1 if uid in t1 else 2),
                "at": m.played_at,
            })
            ratings[uid] = after
            games[uid] = games.get(uid, 0) + 1
        replayed += 1
    for uid in games:
        conn.execute(
            sa.text("UPDATE users SET rating = :r WHERE id = :id"),
            {"r": ratings[uid], "id": uid},
        )
    conn.execute(sa.text(sync_levels_sql()))
    return replayed
