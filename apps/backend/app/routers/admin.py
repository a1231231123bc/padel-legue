from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_admin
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
    """All queries use raw SQL for reliability — no ORM enum serialization issues."""
    now = datetime.now(UTC)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    try:
        return await _build_dashboard(db, week_ago, month_ago)
    except Exception as exc:
        import traceback
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}\n{traceback.format_exc()[-500:]}")


async def _build_dashboard(db: AsyncSession, week_ago: datetime, month_ago: datetime) -> dict:
    # ── Users ────────────────────────────────────────────────
    total_users = (await db.execute(text("SELECT COUNT(*) FROM users"))).scalar() or 0
    new_users_week = (await db.execute(text(
        "SELECT COUNT(*) FROM users WHERE created_at >= :t"
    ), {"t": week_ago})).scalar() or 0
    new_users_month = (await db.execute(text(
        "SELECT COUNT(*) FROM users WHERE created_at >= :t"
    ), {"t": month_ago})).scalar() or 0

    levels_rows = (await db.execute(text(
        "SELECT level, COUNT(*) FROM users GROUP BY level"
    ))).all()
    levels_distribution = {str(r[0]): r[1] for r in levels_rows}

    roles_rows = (await db.execute(text(
        "SELECT role, COUNT(*) FROM users GROUP BY role"
    ))).all()
    roles_distribution = {str(r[0]): r[1] for r in roles_rows}

    # ── Tournaments ──────────────────────────────────────────
    total_tournaments = (await db.execute(text("SELECT COUNT(*) FROM tournaments"))).scalar() or 0

    t_status_rows = (await db.execute(text(
        "SELECT status, COUNT(*) FROM tournaments GROUP BY status"
    ))).all()
    tournaments_by_status = {str(r[0]): r[1] for r in t_status_rows}

    t_format_rows = (await db.execute(text(
        "SELECT format, COUNT(*) FROM tournaments GROUP BY format"
    ))).all()
    tournaments_by_format = {str(r[0]): r[1] for r in t_format_rows}

    total_participants = (await db.execute(text(
        "SELECT COUNT(*) FROM tournament_participants"
    ))).scalar() or 0

    avg_participants = 0.0
    if total_tournaments > 0:
        avg_res = (await db.execute(text(
            "SELECT AVG(cnt) FROM (SELECT COUNT(*) AS cnt FROM tournament_participants GROUP BY tournament_id) sub"
        ))).scalar()
        avg_participants = round(float(avg_res or 0), 1)

    total_matches = (await db.execute(text("SELECT COUNT(*) FROM tournament_matches"))).scalar() or 0
    m_status_rows = (await db.execute(text(
        "SELECT status, COUNT(*) FROM tournament_matches GROUP BY status"
    ))).all()
    matches_by_status = {str(r[0]): r[1] for r in m_status_rows}

    # ── Bookings ─────────────────────────────────────────────
    total_bookings = (await db.execute(text("SELECT COUNT(*) FROM bookings"))).scalar() or 0
    b_status_rows = (await db.execute(text(
        "SELECT status, COUNT(*) FROM bookings GROUP BY status"
    ))).all()
    bookings_by_status = {str(r[0]): r[1] for r in b_status_rows}

    total_revenue = (await db.execute(text(
        "SELECT COALESCE(SUM(total_price), 0) FROM bookings WHERE status IN ('confirmed', 'completed')"
    ))).scalar() or 0

    # ── Courts ───────────────────────────────────────────────
    total_courts = (await db.execute(text("SELECT COUNT(*) FROM courts"))).scalar() or 0
    active_courts = (await db.execute(text("SELECT COUNT(*) FROM courts WHERE is_active = true"))).scalar() or 0

    # ── Notifications ────────────────────────────────────────
    total_notifications = (await db.execute(text("SELECT COUNT(*) FROM notifications"))).scalar() or 0
    unread_notifications = (await db.execute(text("SELECT COUNT(*) FROM notifications WHERE is_read = false"))).scalar() or 0

    # ── User growth: last 30 days ────────────────────────────
    ug_rows = (await db.execute(text(
        "SELECT DATE_TRUNC('day', created_at)::date AS d, COUNT(*) "
        "FROM users WHERE created_at >= :t GROUP BY d ORDER BY d"
    ), {"t": month_ago})).all()
    user_growth = [{"date": str(r[0]), "count": r[1]} for r in ug_rows]

    # ── Tournament growth: last 30 days ──────────────────────
    tg_rows = (await db.execute(text(
        "SELECT DATE_TRUNC('day', created_at)::date AS d, COUNT(*) "
        "FROM tournaments WHERE created_at >= :t GROUP BY d ORDER BY d"
    ), {"t": month_ago})).all()
    tournament_growth = [{"date": str(r[0]), "count": r[1]} for r in tg_rows]

    # ── Top players ──────────────────────────────────────────
    tp_rows = (await db.execute(text(
        "SELECT id, first_name, last_name, level, games_count, wins_count, rating "
        "FROM users ORDER BY games_count DESC LIMIT 10"
    ))).all()
    top_players = [
        {
            "id": r[0],
            "name": f"{r[1]} {r[2] or ''}".strip(),
            "level": str(r[3]),
            "games": r[4],
            "wins": r[5],
            "rating": round(float(r[6]), 1),
        }
        for r in tp_rows
    ]

    # ── Recent tournaments ───────────────────────────────────
    rt_rows = (await db.execute(text(
        "SELECT id, title, status, date, format, max_participants "
        "FROM tournaments ORDER BY created_at DESC LIMIT 5"
    ))).all()
    recent_tournaments = [
        {"id": r[0], "title": r[1], "status": str(r[2]), "date": str(r[3]), "format": str(r[4]), "max_participants": r[5]}
        for r in rt_rows
    ]

    # ── Payments & wallets ───────────────────────────────────
    payments_data = await _get_payments_stats(db)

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
    """Query payment/wallet tables (shared DB) via raw SQL."""
    result: dict = {
        "total": 0, "by_status": {}, "gmv": 0, "avg_amount": 0,
        "refunds_count": 0, "refunds_sum": 0, "total_fees": 0,
        "wallets_total": 0, "wallets_balance_sum": 0, "wallets_nonzero": 0,
        "recent": [],
    }

    try:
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
