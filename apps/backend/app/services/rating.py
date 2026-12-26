"""Global player rating (Lunda-style 1.0–7.0 scale).

Every player has one number, ``users.rating``, on the common padel scale
1.0 (beginner) … 7.0 (pro). It starts from the self-assessed level and then
moves after every completed doubles match, Elo-style:

* team strength = average rating of its two players;
* expected result  E = 1 / (1 + 10 ** ((R_opp - R_team) / SCALE));
* change           Δ = K · margin · (result − E), result 1 for a win, 0 for a loss.

``K`` is larger for the first ``PROVISIONAL_GAMES`` games so a new player's
rating settles quickly, then shrinks. ``margin`` gives a bit more weight to
a convincing win (6-0 6-1) than to a tight one (7-6 7-6). Beating stronger
opponents earns more, losing to weaker ones costs more.

Walkovers and matches with an empty slot don't change ratings.
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rating import RatingChange
from app.models.tournament import TournamentMatch
from app.models.user import User

RATING_MIN = 1.0
RATING_MAX = 7.0
SCALE = 2.0  # a 2.0 gap = 10:1 odds; a 0.5 gap ≈ 64% for the stronger team
K_PROVISIONAL = 0.20
K_STABLE = 0.08
PROVISIONAL_GAMES = 10

# Rating bands per level (Bloom club table, Dec 2026). Rating ≥ 4.75 is B;
# the club doesn't use A, so anything above stays B.
#   D- 1.50–1.99 · D 2.00–2.49 · D+ 2.50–2.99 · C- 3.00–3.49
#   C  3.50–3.99 · C+ 4.00–4.74 · B 4.75+
RATING_BANDS: list[tuple[float, str]] = [
    (4.75, "B"),
    (4.00, "C+"),
    (3.50, "C"),
    (3.00, "C-"),
    (2.50, "D+"),
    (2.00, "D"),
]
LOWEST_LEVEL = "D-"

# Self-assessed level → starting rating: the middle of that level's band.
LEVEL_TO_RATING: dict[str, float] = {
    "D-": 1.75,
    "D": 2.25,
    "D+": 2.75,
    "C-": 3.25,
    "C": 3.75,
    "C+": 4.35,
}
DEFAULT_RATING = LEVEL_TO_RATING["C"]


def rating_for_level(level: str | None) -> float:
    return LEVEL_TO_RATING.get((level or "").strip().upper(), DEFAULT_RATING)


def level_for_rating(rating: float | None) -> str:
    """Level band a rating falls into (D- … C+, B)."""
    if rating is None:
        return LOWEST_LEVEL
    for floor, level in RATING_BANDS:
        if rating >= floor - 1e-9:
            return level
    return LOWEST_LEVEL


# Profile levels the app knows (tournament limits, pickers). B exists only on
# the rating scale for now, so a B rating keeps C+ as the profile level.
PROFILE_LEVELS = ("D-", "D", "D+", "C-", "C", "C+")


def profile_level_for_rating(rating: float | None) -> str:
    """Profile level (users.level) that matches a rating, capped at C+."""
    level = level_for_rating(rating)
    return level if level in PROFILE_LEVELS else PROFILE_LEVELS[-1]


def sync_level_with_rating(user: User) -> None:
    """Set the profile level from the rating (after the rating changed)."""
    level = profile_level_for_rating(user.rating)
    if user.level != level:
        user.level = level


def sync_levels_sql() -> str:
    """SQL that sets every users.level from users.rating (capped at C+)."""
    cases = " ".join(
        f"WHEN rating >= {floor} THEN '{profile_level_for_rating(floor)}'"
        for floor, _ in RATING_BANDS
    )
    return f"UPDATE users SET level = CASE {cases} ELSE '{LOWEST_LEVEL}' END"


def rating_band(level: str) -> tuple[float, float]:
    """[low, high) rating range of a level band, for filtering."""
    bounds = [(f, lv) for f, lv in RATING_BANDS] + [(0.0, LOWEST_LEVEL)]
    for i, (floor, lv) in enumerate(bounds):
        if lv == level:
            high = bounds[i - 1][0] if i > 0 else 100.0
            return floor, high
    raise ValueError(level)


def expected_score(team_rating: float, opp_rating: float) -> float:
    return 1.0 / (1.0 + 10 ** ((opp_rating - team_rating) / SCALE))


def k_factor(games_played: int) -> float:
    return K_PROVISIONAL if games_played < PROVISIONAL_GAMES else K_STABLE


def _games(score: str | None) -> tuple[int, int] | None:
    """'6-3, 7-5' → (13, 8). None if the score can't be parsed."""
    if not score:
        return None
    a = b = 0
    ok = False
    for part in score.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        for sep in ("-", ":"):
            if sep in part:
                left, right = part.split(sep, 1)
                try:
                    a += int(left.strip())
                    b += int(right.strip())
                    ok = True
                except ValueError:
                    pass
                break
    return (a, b) if ok else None


def margin_multiplier(score_team1: str | None, score_team2: str | None) -> float:
    """1.0 for a tight match, up to 1.5 for a rout. 1.0 if no usable score."""
    games = _games(score_team1) or _games(score_team2)
    if games is None:
        return 1.0
    total = games[0] + games[1]
    if total <= 0:
        return 1.0
    share = abs(games[0] - games[1]) / total  # 0 … 1
    return 1.0 + 0.5 * min(share, 1.0)


def clamp(value: float) -> float:
    return max(RATING_MIN, min(RATING_MAX, value))


def match_rating_update(
    *,
    ratings: dict[int, float],
    games: dict[int, int],
    team1: list[int],
    team2: list[int],
    winner_team: int | None,
    score_team1: str | None,
    score_team2: str | None,
) -> dict[int, float]:
    """Pure Elo step for one doubles match → new rating per player id.

    ``winner_team=None`` is a draw: half a win for both teams.
    ``games`` is each player's match count *before* this match (K-factor).
    """
    r1 = sum(ratings[i] for i in team1) / 2
    r2 = sum(ratings[i] for i in team2) / 2
    e1 = expected_score(r1, r2)
    margin = margin_multiplier(score_team1, score_team2)
    out: dict[int, float] = {}
    for ids, expected, team_no in ((team1, e1, 1), (team2, 1.0 - e1, 2)):
        result = 0.5 if winner_team is None else 1.0 if winner_team == team_no else 0.0
        for uid in ids:
            delta = k_factor(games.get(uid, 0)) * margin * (result - expected)
            out[uid] = round(clamp(ratings[uid] + delta), 4)
    return out


async def apply_match_rating(db: AsyncSession, match: TournamentMatch) -> list[RatingChange]:
    """Update players' global ratings for a just-completed match.

    Idempotent: does nothing if this match already produced rating changes.
    Must be called *before* games_count is incremented for this match (the
    K-factor uses the number of games played before it). Does not commit.
    """
    if getattr(match, "is_walkover", False) or match.winner_team not in (1, 2, None):
        return []
    t1_ids = [match.team1_player1_id, match.team1_player2_id]
    t2_ids = [match.team2_player1_id, match.team2_player2_id]
    if not all(t1_ids) or not all(t2_ids):
        return []
    if len(set(t1_ids + t2_ids)) != 4:
        return []

    already = await db.execute(
        select(RatingChange.id).where(RatingChange.match_id == match.id).limit(1)
    )
    if already.first() is not None:
        return []

    users = {
        u.id: u
        for u in (await db.execute(select(User).where(User.id.in_(t1_ids + t2_ids)))).scalars()
    }
    if len(users) != 4:
        return []

    new_ratings = match_rating_update(
        ratings={uid: users[uid].rating for uid in users},
        games={uid: users[uid].games_count for uid in users},
        team1=t1_ids,
        team2=t2_ids,
        winner_team=match.winner_team,
        score_team1=match.score_team1,
        score_team2=match.score_team2,
    )
    changes: list[RatingChange] = []
    for uid, after in new_ratings.items():
        user = users[uid]
        before = user.rating
        user.rating = after
        sync_level_with_rating(user)
        change = RatingChange(
            user_id=uid,
            match_id=match.id,
            rating_before=before,
            rating_after=after,
            delta=round(after - before, 4),
            won=match.winner_team == (1 if uid in t1_ids else 2),
        )
        db.add(change)
        changes.append(change)
    await db.flush()
    return changes


async def revert_match_rating(db: AsyncSession, match_id: int) -> int:
    """Undo the rating changes a match produced (admin erased its result).

    Subtracts each player's delta from their current rating, so later
    matches keep their effect. Returns the number of players touched.
    """
    rows = (
        await db.execute(select(RatingChange).where(RatingChange.match_id == match_id))
    ).scalars().all()
    if not rows:
        return 0
    users = {
        u.id: u
        for u in (
            await db.execute(select(User).where(User.id.in_([r.user_id for r in rows])))
        ).scalars()
    }
    for r in rows:
        user = users.get(r.user_id)
        if user is not None:
            user.rating = round(clamp(user.rating - r.delta), 4)
            sync_level_with_rating(user)
    await db.execute(delete(RatingChange).where(RatingChange.match_id == match_id))
    await db.flush()
    return len(rows)
