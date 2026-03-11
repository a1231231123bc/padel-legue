from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_admin
from app.models.booking import Booking
from app.models.court import Court
from app.models.notification import Notification
from app.models.tournament import Tournament, TournamentMatch, TournamentParticipant
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.court import AdminCourtCreateRequest, CourtCreate, CourtOut
from app.schemas.user import AdminUserGrantRequest, UserCreate, UserOut
from app.services.court import CourtService

router = APIRouter()


# ── Existing admin endpoints ────────────────────────────────


@router.post("/users/grant", response_model=UserOut)
async def grant_user_access(
    payload: AdminUserGrantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> UserOut:
    repo = UserRepository(db)
    target = await repo.get_by_telegram_id(payload.telegram_id)
    if not target:
        target = await repo.create(
            UserCreate(
                telegram_id=payload.telegram_id,
                first_name=f"User {payload.telegram_id}",
            )
        )

    if payload.role == UserRole.superadmin and current_user.role != UserRole.superadmin.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only superadmin can assign superadmin")

    target.role = payload.role.value
    if payload.role in {UserRole.admin, UserRole.superadmin}:
        target.organizer_approved = True
    elif payload.role == UserRole.organizer:
        target.organizer_approved = payload.organizer_approved
    else:
        target.organizer_approved = False

    await db.flush()
    return UserOut.model_validate(target)


@router.post("/courts", response_model=CourtOut, status_code=status.HTTP_201_CREATED)
async def create_court(
    payload: AdminCourtCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> CourtOut:
    service = CourtService(db)
    return await service.create_court(
        CourtCreate(
            name=payload.name.strip(),
            maps_url=str(payload.maps_url),
            price_per_hour=1,
        )
    )


# ── Dashboard overview ──────────────────────────────────────


@router.get("/dashboard")
async def dashboard_overview(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    now = datetime.now(UTC)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    # Users
    total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
    new_users_week = (await db.execute(
        select(func.count(User.id)).where(User.created_at >= week_ago)
    )).scalar() or 0
    new_users_month = (await db.execute(
        select(func.count(User.id)).where(User.created_at >= month_ago)
    )).scalar() or 0

    levels_rows = (await db.execute(
        select(User.level, func.count(User.id)).group_by(User.level)
    )).all()
    levels_distribution = {row[0]: row[1] for row in levels_rows}

    roles_rows = (await db.execute(
        select(User.role, func.count(User.id)).group_by(User.role)
    )).all()
    roles_distribution = {row[0]: row[1] for row in roles_rows}

    # Tournaments
    total_tournaments = (await db.execute(select(func.count(Tournament.id)))).scalar() or 0
    tournaments_status_rows = (await db.execute(
        select(Tournament.status, func.count(Tournament.id)).group_by(Tournament.status)
    )).all()
    tournaments_by_status = {row[0]: row[1] for row in tournaments_status_rows}

    tournaments_format_rows = (await db.execute(
        select(Tournament.format, func.count(Tournament.id)).group_by(Tournament.format)
    )).all()
    tournaments_by_format = {row[0]: row[1] for row in tournaments_format_rows}

    total_participants = (await db.execute(select(func.count(TournamentParticipant.id)))).scalar() or 0
    avg_participants = 0.0
    if total_tournaments > 0:
        avg_res = (await db.execute(
            select(func.avg(func.count(TournamentParticipant.id)))
            .select_from(TournamentParticipant)
            .group_by(TournamentParticipant.tournament_id)
        )).scalar()
        avg_participants = round(float(avg_res or 0), 1)

    total_matches = (await db.execute(select(func.count(TournamentMatch.id)))).scalar() or 0
    matches_status_rows = (await db.execute(
        select(TournamentMatch.status, func.count(TournamentMatch.id)).group_by(TournamentMatch.status)
    )).all()
    matches_by_status = {row[0].value if hasattr(row[0], "value") else str(row[0]): row[1] for row in matches_status_rows}

    # Bookings
    total_bookings = (await db.execute(select(func.count(Booking.id)))).scalar() or 0
    bookings_status_rows = (await db.execute(
        select(Booking.status, func.count(Booking.id)).group_by(Booking.status)
    )).all()
    bookings_by_status = {
        row[0].value if hasattr(row[0], "value") else str(row[0]): row[1]
        for row in bookings_status_rows
    }
    total_revenue = (await db.execute(
        select(func.coalesce(func.sum(Booking.total_price), 0))
        .where(Booking.status.in_(["confirmed", "completed"]))
    )).scalar() or 0

    # Courts
    total_courts = (await db.execute(select(func.count(Court.id)))).scalar() or 0
    active_courts = (await db.execute(
        select(func.count(Court.id)).where(Court.is_active.is_(True))
    )).scalar() or 0

    # Notifications
    total_notifications = (await db.execute(select(func.count(Notification.id)))).scalar() or 0
    unread_notifications = (await db.execute(
        select(func.count(Notification.id)).where(Notification.is_read.is_(False))
    )).scalar() or 0

    # Payments & wallets (shared DB via raw SQL)
    payments_data = await _get_payments_stats(db)

    # User growth: last 30 days (daily)
    user_growth_rows = (await db.execute(
        select(
            func.date_trunc("day", User.created_at).label("day"),
            func.count(User.id),
        )
        .where(User.created_at >= month_ago)
        .group_by("day")
        .order_by("day")
    )).all()
    user_growth = [{"date": row[0].strftime("%Y-%m-%d"), "count": row[1]} for row in user_growth_rows]

    # Tournament growth: last 30 days
    tournament_growth_rows = (await db.execute(
        select(
            func.date_trunc("day", Tournament.created_at).label("day"),
            func.count(Tournament.id),
        )
        .where(Tournament.created_at >= month_ago)
        .group_by("day")
        .order_by("day")
    )).all()
    tournament_growth = [{"date": row[0].strftime("%Y-%m-%d"), "count": row[1]} for row in tournament_growth_rows]

    # Top players by games
    top_players_rows = (await db.execute(
        select(User.id, User.first_name, User.last_name, User.level, User.games_count, User.wins_count, User.rating)
        .order_by(User.games_count.desc())
        .limit(10)
    )).all()
    top_players = [
        {
            "id": r[0], "name": f"{r[1]} {r[2] or ''}".strip(),
            "level": r[3], "games": r[4], "wins": r[5], "rating": round(float(r[6]), 1),
        }
        for r in top_players_rows
    ]

    # Recent tournaments
    recent_tournaments_rows = (await db.execute(
        select(Tournament.id, Tournament.title, Tournament.status, Tournament.date, Tournament.format, Tournament.max_participants)
        .order_by(Tournament.created_at.desc())
        .limit(5)
    )).all()
    recent_tournaments = [
        {
            "id": r[0], "title": r[1],
            "status": r[2].value if hasattr(r[2], "value") else str(r[2]),
            "date": r[3], "format": r[4].value if hasattr(r[4], "value") else str(r[4]),
            "max_participants": r[5],
        }
        for r in recent_tournaments_rows
    ]

    return {
        "users": {
            "total": total_users,
            "new_week": new_users_week,
            "new_month": new_users_month,
            "levels": levels_distribution,
            "roles": roles_distribution,
            "growth": user_growth,
            "top_players": top_players,
        },
        "tournaments": {
            "total": total_tournaments,
            "by_status": tournaments_by_status,
            "by_format": tournaments_by_format,
            "total_participants": total_participants,
            "avg_participants": avg_participants,
            "total_matches": total_matches,
            "matches_by_status": matches_by_status,
            "growth": tournament_growth,
            "recent": recent_tournaments,
        },
        "bookings": {
            "total": total_bookings,
            "by_status": bookings_by_status,
            "revenue": round(float(total_revenue), 2),
        },
        "courts": {
            "total": total_courts,
            "active": active_courts,
        },
        "notifications": {
            "total": total_notifications,
            "unread": unread_notifications,
        },
        "payments": payments_data,
    }


async def _get_payments_stats(db: AsyncSession) -> dict:
    """Query payment/wallet tables (shared DB) via raw SQL to avoid model dependency."""
    result: dict = {
        "total": 0, "by_status": {}, "gmv": 0, "avg_amount": 0,
        "refunds_count": 0, "refunds_sum": 0, "total_fees": 0,
        "wallets_total": 0, "wallets_balance_sum": 0, "wallets_nonzero": 0,
        "recent": [],
    }

    try:
        # Payment stats
        rows = (await db.execute(text(
            "SELECT status, COUNT(*), COALESCE(SUM(amount), 0) FROM payments GROUP BY status"
        ))).all()
        for row in rows:
            st, cnt, total = str(row[0]), int(row[1]), int(row[2])
            result["by_status"][st] = cnt
            result["total"] += cnt
            if st == "completed":
                result["gmv"] = total
            if st == "refunded":
                result["refunds_count"] = cnt
                result["refunds_sum"] = total

        if result["total"] > 0:
            avg = (await db.execute(text(
                "SELECT AVG(amount) FROM payments WHERE status = 'completed'"
            ))).scalar()
            result["avg_amount"] = round(float(avg or 0), 0)

        fees = (await db.execute(text(
            "SELECT COALESCE(SUM(fee_amount), 0) FROM payments WHERE fee_amount IS NOT NULL"
        ))).scalar()
        result["total_fees"] = round(float(fees or 0), 2)

        # Recent payments
        recent = (await db.execute(text(
            "SELECT id, tournament_id, user_id, amount, currency, status, created_at "
            "FROM payments ORDER BY created_at DESC LIMIT 10"
        ))).all()
        result["recent"] = [
            {
                "id": r[0], "tournament_id": r[1], "user_id": r[2],
                "amount": r[3], "currency": r[4], "status": str(r[5]),
                "created_at": r[6].isoformat() if r[6] else None,
            }
            for r in recent
        ]

        # Wallet stats
        w = (await db.execute(text(
            "SELECT COUNT(*), COALESCE(SUM(balance), 0), COUNT(*) FILTER (WHERE balance > 0) "
            "FROM user_wallets"
        ))).one_or_none()
        if w:
            result["wallets_total"] = int(w[0])
            result["wallets_balance_sum"] = int(w[1])
            result["wallets_nonzero"] = int(w[2])

    except Exception:
        pass

    return result
