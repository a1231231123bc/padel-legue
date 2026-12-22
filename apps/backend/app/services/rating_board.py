"""Read side of the global rating: the leaderboard shown on the «Рейтинг» tab."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rating import RatingChange
from app.models.user import User
from app.schemas.user import RatingBoard, RatingEntry
from app.services.rating import level_for_rating, rating_band

TREND_DAYS = 30


def _ranked_filter(level: str | None):
    # Everyone active is on the board; players without matches show their
    # starting rating (from their level) until they play.
    conds = [User.is_active.is_(True)]
    if level:
        # Filter by the level band of the rating, not the self-assessed level.
        low, high = rating_band(level)
        conds.append(User.rating >= low)
        conds.append(User.rating < high)
    return conds


async def _deltas(db: AsyncSession, user_ids: list[int]) -> dict[int, float]:
    if not user_ids:
        return {}
    since = datetime.now(UTC) - timedelta(days=TREND_DAYS)
    rows = await db.execute(
        select(RatingChange.user_id, func.sum(RatingChange.delta))
        .where(RatingChange.user_id.in_(user_ids), RatingChange.created_at >= since)
        .group_by(RatingChange.user_id)
    )
    return {uid: round(float(d or 0.0), 2) for uid, d in rows.all()}


def _entry(u: User, rank: int | None, delta: float) -> RatingEntry:
    return RatingEntry(
        rank=rank,
        user_id=u.id,
        first_name=u.first_name,
        last_name=u.last_name,
        username=u.username,
        photo_url=u.photo_url,
        level=u.level,
        rating=round(u.rating, 2),
        rating_level=level_for_rating(u.rating),
        games_count=u.games_count,
        wins_count=u.wins_count,
        delta_30d=delta,
    )


async def get_rating_board(
    db: AsyncSession,
    *,
    me: User | None,
    level: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> RatingBoard:
    """All active players, best rating first.

    Ties: more games first (a more reliable rating), then lower id.
    """
    conds = _ranked_filter(level)
    total = (await db.execute(select(func.count(User.id)).where(*conds))).scalar_one()
    users = (
        await db.execute(
            select(User)
            .where(*conds)
            .order_by(User.rating.desc(), User.games_count.desc(), User.id.asc())
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()

    ids = [u.id for u in users] + ([me.id] if me else [])
    deltas = await _deltas(db, ids)
    players = [_entry(u, offset + i + 1, deltas.get(u.id, 0.0)) for i, u in enumerate(users)]

    me_entry: RatingEntry | None = None
    if me is not None:
        in_scope = me.is_active and (not level or level_for_rating(me.rating) == level)
        rank: int | None = None
        if in_scope:
            better = await db.execute(
                select(func.count(User.id)).where(
                    *conds,
                    (User.rating > me.rating)
                    | ((User.rating == me.rating) & (User.games_count > me.games_count))
                    | (
                        (User.rating == me.rating)
                        & (User.games_count == me.games_count)
                        & (User.id < me.id)
                    ),
                )
            )
            rank = better.scalar_one() + 1
        me_entry = _entry(me, rank, deltas.get(me.id, 0.0))

    return RatingBoard(total=total, players=players, me=me_entry)
