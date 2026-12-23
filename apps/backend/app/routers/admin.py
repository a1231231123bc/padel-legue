import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import require_admin
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.court import (
    AdminCourtCreateRequest,
    AdminCourtUpdateRequest,
    CourtCreate,
    CourtOut,
)
from app.schemas.user import (
    AdminUserGenderRequest,
    AdminUserGrantRequest,
    AdminUserRatingRequest,
    UserCreate,
    UserOut,
)
from app.services.court import CourtService
from app.services.rating import sync_level_with_rating

logger = logging.getLogger(__name__)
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

    if payload.role == UserRole.superadmin and current_user.acting_role != UserRole.superadmin.value:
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


@router.patch("/users/{user_id}/gender", response_model=UserOut)
async def set_user_gender(
    user_id: int,
    payload: AdminUserGenderRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> UserOut:
    """Fix a player's gender (players can set it only once themselves)."""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    target.gender = payload.gender
    await db.flush()
    return UserOut.model_validate(target)


@router.patch("/users/{user_id}/rating", response_model=UserOut)
async def set_user_rating(
    user_id: int,
    payload: AdminUserRatingRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    """Correct a player's global rating by hand; the profile level follows it."""
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    before = target.rating
    target.rating = round(payload.rating, 2)
    sync_level_with_rating(target)
    await db.flush()
    logger.info(
        "admin %s set rating of user %s: %.2f -> %.2f (level %s)",
        admin.id, target.id, before, target.rating, target.level,
    )
    return UserOut.model_validate(target)


@router.get("/courts", response_model=list[CourtOut])
async def list_courts_admin(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> list[CourtOut]:
    service = CourtService(db)
    return await service.list_all_courts()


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


@router.patch("/courts/{court_id}", response_model=CourtOut)
async def update_court(
    court_id: int,
    payload: AdminCourtUpdateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> CourtOut:
    data = payload.model_dump(exclude_unset=True)
    if "maps_url" in data and data["maps_url"] is not None:
        data["maps_url"] = str(data["maps_url"])
    service = CourtService(db)
    return await service.update_court(court_id, data)


@router.delete("/courts/{court_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_court(
    court_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    service = CourtService(db)
    await service.delete_court(court_id)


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
        logger.exception("Dashboard overview error")
        detail = f"{type(exc).__name__}: {exc}" if settings.environment == "development" else "Internal server error"
        raise HTTPException(status_code=500, detail=detail)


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


# ── Tournament detail dashboard ──────────────────────────────


@router.get("/tournaments/{tournament_id}/dashboard")
async def tournament_dashboard(
    tournament_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    try:
        return await _build_tournament_dashboard(db, tournament_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Tournament dashboard error (id=%s)", tournament_id)
        detail = f"{type(exc).__name__}: {exc}" if settings.environment == "development" else "Internal server error"
        raise HTTPException(status_code=500, detail=detail)


async def _build_tournament_dashboard(db: AsyncSession, tournament_id: int) -> dict:
    # Tournament info
    t = (await db.execute(text(
        "SELECT id, title, description, organizer_id, format, status, date, start_time, "
        "venue_name, courts_count, min_level, max_level, format_settings, max_participants, "
        "entry_code, created_at "
        "FROM tournaments WHERE id = :tid"
    ), {"tid": tournament_id})).one_or_none()
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found")

    # Organizer name
    org = (await db.execute(text(
        "SELECT first_name, last_name, username FROM users WHERE id = :uid"
    ), {"uid": t[3]})).one_or_none()
    organizer_name = f"{org[0]} {org[1] or ''}".strip() if org else f"User #{t[3]}"

    import json
    fmt_settings = t[12] if isinstance(t[12], dict) else (json.loads(t[12]) if t[12] else {})

    tournament_info = {
        "id": t[0], "title": t[1], "description": t[2],
        "organizer_id": t[3], "organizer_name": organizer_name,
        "format": str(t[4]), "status": str(t[5]),
        "date": str(t[6]), "start_time": str(t[7]),
        "venue_name": t[8], "courts_count": t[9],
        "min_level": str(t[10]), "max_level": str(t[11]),
        "format_settings": fmt_settings,
        "max_participants": t[13], "entry_code": t[14],
        "created_at": t[15].isoformat() if t[15] else None,
    }

    # Participants with user info
    p_rows = (await db.execute(text(
        "SELECT tp.id, tp.user_id, tp.partner_id, tp.seed, tp.status, tp.waitlisted_at, "
        "u.first_name, u.last_name, u.username, u.level, u.telegram_id, u.games_count, u.wins_count "
        "FROM tournament_participants tp "
        "JOIN users u ON u.id = tp.user_id "
        "WHERE tp.tournament_id = :tid "
        "ORDER BY tp.id"
    ), {"tid": tournament_id})).all()

    participant_user_ids = [r[1] for r in p_rows]

    # Payment info for these participants (from payments table)
    payments_map: dict[int, dict] = {}
    if participant_user_ids:
        pay_rows = (await db.execute(text(
            "SELECT user_id, id, amount, currency, status, ziina_intent_id, paid_at, created_at "
            "FROM payments "
            "WHERE tournament_id = :tid AND user_id = ANY(:uids) "
            "ORDER BY created_at DESC"
        ), {"tid": tournament_id, "uids": participant_user_ids})).all()
        for r in pay_rows:
            uid = r[0]
            if uid not in payments_map:
                payments_map[uid] = {
                    "payment_id": r[1], "amount": r[2], "currency": r[3],
                    "status": str(r[4]),
                    "intent_id": r[5],
                    "paid_at": r[6].isoformat() if r[6] else None,
                    "created_at": r[7].isoformat() if r[7] else None,
                }

    # Wallet transactions for this tournament
    wallet_map: dict[int, dict] = {}
    try:
        wt_rows = (await db.execute(text(
            "SELECT user_id, type, amount, balance_after, created_at "
            "FROM wallet_transactions "
            "WHERE reference_type = 'tournament' AND reference_id = :tid "
            "ORDER BY created_at DESC"
        ), {"tid": tournament_id})).all()
        for r in wt_rows:
            uid = r[0]
            if uid not in wallet_map:
                wallet_map[uid] = []
            wallet_map[uid].append({
                "type": str(r[1]), "amount": r[2],
                "balance_after": r[3],
                "created_at": r[4].isoformat() if r[4] else None,
            })
    except Exception:
        logger.exception("Failed to load wallet transactions for tournament %s", tournament_id)

    participants = []
    for r in p_rows:
        uid = r[1]
        payment = payments_map.get(uid)
        wallet_txns = wallet_map.get(uid, [])

        pay_method = "none"
        if payment and payment["status"] == "completed":
            pay_method = "card"
        if wallet_txns:
            has_debit = any(tx["type"] == "tournament_debit" for tx in wallet_txns)
            if has_debit and payment and payment["status"] == "completed":
                pay_method = "wallet+card"
            elif has_debit:
                pay_method = "wallet"

        participants.append({
            "participant_id": r[0],
            "user_id": uid,
            "partner_id": r[2],
            "seed": r[3],
            "status": str(r[4]),
            "waitlisted_at": r[5].isoformat() if r[5] else None,
            "name": f"{r[6]} {r[7] or ''}".strip(),
            "username": r[8],
            "level": str(r[9]),
            "telegram_id": r[10],
            "games_count": r[11],
            "wins_count": r[12],
            "payment": payment,
            "wallet_transactions": wallet_txns,
            "pay_method": pay_method,
        })

    # Summary
    total_confirmed = sum(1 for p in participants if p["status"] == "confirmed")
    total_waitlisted = sum(1 for p in participants if p["status"] == "waitlisted")
    total_paid_card = sum(1 for p in participants if p["pay_method"] in ("card", "wallet+card"))
    total_paid_wallet = sum(1 for p in participants if p["pay_method"] in ("wallet", "wallet+card"))
    total_unpaid = sum(1 for p in participants if p["pay_method"] == "none")
    total_revenue = sum((p["payment"]["amount"] or 0) for p in participants if p["payment"] and p["payment"]["status"] == "completed")

    return {
        "tournament": tournament_info,
        "participants": participants,
        "summary": {
            "total_participants": len(participants),
            "confirmed": total_confirmed,
            "waitlisted": total_waitlisted,
            "paid_card": total_paid_card,
            "paid_wallet": total_paid_wallet,
            "unpaid": total_unpaid,
            "total_revenue": total_revenue,
            "fill_rate": round(len(participants) / t[13] * 100, 1) if t[13] > 0 else 0,
        },
    }


# ── Player detail dashboard ──────────────────────────────────


@router.get("/users/{user_id}/dashboard")
async def user_dashboard(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> dict:
    try:
        return await _build_user_dashboard(db, user_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("User dashboard error (id=%s)", user_id)
        detail = f"{type(exc).__name__}: {exc}" if settings.environment == "development" else "Internal server error"
        raise HTTPException(status_code=500, detail=detail)


async def _build_user_dashboard(db: AsyncSession, user_id: int) -> dict:
    # User info
    u = (await db.execute(text(
        "SELECT id, telegram_id, username, first_name, last_name, photo_url, "
        "level, role, organizer_approved, is_active, games_count, wins_count, rating, "
        "created_at, updated_at, gender "
        "FROM users WHERE id = :uid"
    ), {"uid": user_id})).one_or_none()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")

    user_info = {
        "id": u[0], "telegram_id": u[1], "username": u[2],
        "first_name": u[3], "last_name": u[4], "photo_url": u[5],
        "name": f"{u[3]} {u[4] or ''}".strip(),
        "level": str(u[6]), "role": str(u[7]),
        "organizer_approved": u[8], "is_active": u[9],
        "games_count": u[10], "wins_count": u[11],
        "rating": round(float(u[12]), 1),
        "winrate": round(u[11] / u[10] * 100, 1) if u[10] > 0 else 0,
        "created_at": u[13].isoformat() if u[13] else None,
        "updated_at": u[14].isoformat() if u[14] else None,
        "gender": u[15],
    }

    # Tournaments participated
    tp_rows = (await db.execute(text(
        "SELECT t.id, t.title, t.status, t.date, t.format, tp.status AS p_status "
        "FROM tournament_participants tp "
        "JOIN tournaments t ON t.id = tp.tournament_id "
        "WHERE tp.user_id = :uid "
        "ORDER BY t.date DESC"
    ), {"uid": user_id})).all()
    tournaments = [
        {
            "id": r[0], "title": r[1], "status": str(r[2]),
            "date": str(r[3]), "format": str(r[4]),
            "participant_status": str(r[5]),
        }
        for r in tp_rows
    ]

    # Tournaments organized
    org_rows = (await db.execute(text(
        "SELECT id, title, status, date, format, max_participants "
        "FROM tournaments WHERE organizer_id = :uid "
        "ORDER BY date DESC"
    ), {"uid": user_id})).all()
    organized = [
        {"id": r[0], "title": r[1], "status": str(r[2]), "date": str(r[3]), "format": str(r[4]), "max_participants": r[5]}
        for r in org_rows
    ]

    # Bookings
    bk_rows = (await db.execute(text(
        "SELECT b.id, b.code, b.status, b.date, b.start_time, b.total_price, b.currency "
        "FROM booking_players bp "
        "JOIN bookings b ON b.id = bp.booking_id "
        "WHERE bp.user_id = :uid "
        "ORDER BY b.date DESC "
        "LIMIT 20"
    ), {"uid": user_id})).all()
    bookings = [
        {
            "id": r[0], "code": r[1], "status": str(r[2]),
            "date": str(r[3]), "start_time": str(r[4]),
            "total_price": float(r[5]), "currency": r[6],
        }
        for r in bk_rows
    ]

    # Payments
    payments: list[dict] = []
    try:
        pay_rows = (await db.execute(text(
            "SELECT id, tournament_id, booking_id, amount, currency, status, "
            "ziina_intent_id, paid_at, created_at "
            "FROM payments WHERE user_id = :uid "
            "ORDER BY created_at DESC LIMIT 20"
        ), {"uid": user_id})).all()
        payments = [
            {
                "id": r[0], "tournament_id": r[1], "booking_id": r[2],
                "amount": r[3], "currency": r[4], "status": str(r[5]),
                "intent_id": r[6],
                "paid_at": r[7].isoformat() if r[7] else None,
                "created_at": r[8].isoformat() if r[8] else None,
            }
            for r in pay_rows
        ]
    except Exception:
        logger.exception("Failed to load payments for user %s", user_id)

    # Wallet
    wallet: dict | None = None
    wallet_txns: list[dict] = []
    try:
        w = (await db.execute(text(
            "SELECT COALESCE(SUM(t.amount), 0), w.currency, w.updated_at "
            "FROM user_wallets w LEFT JOIN wallet_transactions t ON t.user_id = w.user_id "
            "WHERE w.user_id = :uid GROUP BY w.id"
        ), {"uid": user_id})).one_or_none()
        if w:
            wallet = {"balance": int(w[0]), "currency": w[1], "updated_at": w[2].isoformat() if w[2] else None}

        wt_rows = (await db.execute(text(
            "SELECT type, amount, reference_type, reference_id, description, balance_after, created_at "
            "FROM wallet_transactions WHERE user_id = :uid "
            "ORDER BY created_at DESC LIMIT 30"
        ), {"uid": user_id})).all()
        wallet_txns = [
            {
                "type": str(r[0]), "amount": r[1],
                "reference_type": r[2], "reference_id": r[3],
                "description": r[4], "balance_after": r[5],
                "created_at": r[6].isoformat() if r[6] else None,
            }
            for r in wt_rows
        ]
    except Exception:
        logger.exception("Failed to load wallet for user %s", user_id)

    # Summary
    total_spent = sum(p["amount"] for p in payments if p["status"] == "completed")
    total_refunded = sum(p["amount"] for p in payments if p["status"] == "refunded")

    return {
        "user": user_info,
        "tournaments": tournaments,
        "organized": organized,
        "bookings": bookings,
        "payments": payments,
        "wallet": wallet,
        "wallet_transactions": wallet_txns,
        "summary": {
            "tournaments_played": len(tournaments),
            "tournaments_organized": len(organized),
            "bookings_count": len(bookings),
            "payments_count": len(payments),
            "total_spent": total_spent,
            "total_refunded": total_refunded,
            "wallet_balance": wallet["balance"] if wallet else 0,
        },
    }


# ── Payments list ─────────────────────────────────────────────


@router.get("/payments")
async def admin_payments_list(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
    status_filter: str | None = None,
    type_filter: str | None = None,
    page: int = 1,
    per_page: int = 50,
) -> dict:
    """
    Paginated payments list with optional filters.
    status_filter: completed, refunded, failed, cancelled, created, pending
    type_filter: tournament, booking, wallet
    """
    try:
        return await _build_payments_list(db, status_filter, type_filter, page, per_page)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Admin payments list error")
        detail = f"{type(exc).__name__}: {exc}" if settings.environment == "development" else "Internal server error"
        raise HTTPException(status_code=500, detail=detail)


async def _build_payments_list(
    db: AsyncSession,
    status_filter: str | None,
    type_filter: str | None,
    page: int,
    per_page: int,
) -> dict:
    per_page = max(1, min(per_page, 100))
    page = max(1, page)
    offset = (page - 1) * per_page

    where_clauses: list[str] = []
    params: dict = {}

    if status_filter:
        where_clauses.append("p.status = :status")
        params["status"] = status_filter

    if type_filter == "tournament":
        where_clauses.append("p.tournament_id IS NOT NULL")
    elif type_filter == "booking":
        where_clauses.append("p.booking_id IS NOT NULL AND p.tournament_id IS NULL")
    elif type_filter == "wallet":
        where_clauses.append("p.ziina_intent_id LIKE 'wallet-%'")

    where_sql = (" AND " + " AND ".join(where_clauses)) if where_clauses else ""

    # Total count
    count_row = (await db.execute(text(
        f"SELECT COUNT(*) FROM payments p WHERE 1=1{where_sql}"
    ), params)).scalar() or 0

    # Summary stats for filtered set
    stats_row = (await db.execute(text(
        f"SELECT "
        f"  COALESCE(SUM(CASE WHEN p.status = 'completed' THEN p.amount ELSE 0 END), 0), "
        f"  COALESCE(SUM(CASE WHEN p.status = 'refunded' THEN p.amount ELSE 0 END), 0), "
        f"  COUNT(*) FILTER (WHERE p.status = 'completed'), "
        f"  COUNT(*) FILTER (WHERE p.status = 'refunded'), "
        f"  COUNT(*) FILTER (WHERE p.status = 'failed'), "
        f"  COUNT(*) FILTER (WHERE p.status = 'cancelled') "
        f"FROM payments p WHERE 1=1{where_sql}"
    ), params)).one()

    summary = {
        "total_count": int(count_row),
        "gmv": int(stats_row[0]),
        "refunded_sum": int(stats_row[1]),
        "completed_count": int(stats_row[2]),
        "refunded_count": int(stats_row[3]),
        "failed_count": int(stats_row[4]),
        "cancelled_count": int(stats_row[5]),
    }

    # Paginated rows with user info
    rows = (await db.execute(text(
        f"SELECT p.id, p.tournament_id, p.booking_id, p.user_id, "
        f"  p.amount, p.wallet_amount, p.currency, p.status, "
        f"  p.ziina_intent_id, p.fee_amount, "
        f"  p.paid_at, p.refunded_at, p.created_at, p.error_message, "
        f"  u.first_name, u.last_name, u.username, u.telegram_id, "
        f"  t.title AS tournament_title "
        f"FROM payments p "
        f"LEFT JOIN users u ON u.id = p.user_id "
        f"LEFT JOIN tournaments t ON t.id = p.tournament_id "
        f"WHERE 1=1{where_sql} "
        f"ORDER BY p.created_at DESC "
        f"LIMIT :lim OFFSET :off"
    ), {**params, "lim": per_page, "off": offset})).all()

    payments = []
    for r in rows:
        is_wallet = str(r[8]).startswith("wallet-") if r[8] else False
        method = "wallet" if is_wallet else "card"
        if r[5] and r[5] > 0 and not is_wallet:
            method = "wallet+card"

        name = f"{r[14] or ''} {r[15] or ''}".strip() or None

        payments.append({
            "id": r[0],
            "tournament_id": r[1],
            "booking_id": r[2],
            "user_id": r[3],
            "amount": r[4],
            "wallet_amount": r[5] or 0,
            "currency": r[6],
            "status": str(r[7]),
            "intent_id": r[8],
            "fee_amount": round(float(r[9]), 2) if r[9] else None,
            "paid_at": r[10].isoformat() if r[10] else None,
            "refunded_at": r[11].isoformat() if r[11] else None,
            "created_at": r[12].isoformat() if r[12] else None,
            "error_message": r[13],
            "method": method,
            "user_name": name,
            "user_username": r[16],
            "user_telegram_id": r[17],
            "tournament_title": r[18],
        })

    return {
        "payments": payments,
        "summary": summary,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, -(-int(count_row) // per_page)),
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
            "FROM (SELECT COALESCE(SUM(t.amount), 0) AS balance "
            "FROM user_wallets w LEFT JOIN wallet_transactions t ON t.user_id = w.user_id "
            "GROUP BY w.id) AS wallets"
        ))).one_or_none()
        if w:
            result["wallets_total"] = int(w[0])
            result["wallets_balance_sum"] = int(w[1])
            result["wallets_nonzero"] = int(w[2])
    except Exception:
        logger.exception("Failed to load admin dashboard stats")

    return result
