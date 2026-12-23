"""Payments HTTP API. Mounted at /api/v1/payments.

Migrated from the standalone ``apps/payments`` service into the backend
modular monolith on 2026-05. Compared to the original:

* Auth uses backend's ``get_current_user`` (full User object) instead of
  the previous ad-hoc ``get_telegram_user`` dict.
* Wallet ops live in ``app.domains.payments.services.wallet`` and are
  reused by other domains.
* Post-payment side-effects (editing the pay-or-decline DM) are direct
  function calls instead of an internal HTTP round-trip.
* Existing booking and tournament tables are referenced via SQLAlchemy
  models / raw SQL in the same DB session.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_admin, require_organizer_or_admin
from app.domains.accounting.models import AccountingEntry
from app.domains.accounting.service import lock_book, player_price_fils, today
from app.domains.payments.accounts import game_account, recent_links
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.schemas.payment import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    PaymentStatusResponse,
    RefundRequest,
    RefundResponse,
)
from app.domains.payments.services import receipts
from app.domains.payments.services.balance import (
    BalanceError,
    fee_left,
    pay_fee_from_balance,
    remove_payment_fees,
)
from app.domains.payments.services.card_payment import (
    CURRENCY,
    OPEN_STATUSES,
    card_part,
    intent_expiry,
    is_fresh,
    keep_on_balance,
    one_checkout_at_a_time,
    sync_payment,
)
from app.domains.payments.services.free_games import FreeGameError, grants_left, use_free_game
from app.domains.payments.services.leave_refund import refund_on_leave
from app.domains.payments.services.post_payment import (
    edit_tournament_pay_dm_to_paid,
)
from app.domains.payments.services.wallet import (
    credit_wallet,
    debit_wallet,
    get_balance,
    get_or_create_wallet,
)
from app.domains.payments.services.ziina import ZiinaError, client_for
from app.i18n import tr
from app.models.tournament import (
    ParticipantStatus,
    Tournament,
    TournamentParticipant,
    TournamentStatus,
)
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()

# https://docs.ziina.com/api-reference/webhook
ZIINA_WEBHOOK_IPS = {"3.29.184.186", "3.29.190.95", "20.233.47.127", "13.202.161.181"}


# Payment.ziina_raw_status while a refund to the card is on its way.
REFUND_PENDING = "refund_pending"


def _verify_webhook_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret:
        if settings.environment == "production":
            logger.error("ZIINA_WEBHOOK_SECRET not set in production — rejecting webhook")
            return False
        logger.warning("ZIINA_WEBHOOK_SECRET not set — skipping HMAC verification (dev only)")
        return True
    expected = hmac.new(
        secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def _build_redirect_urls(payment_id: int) -> tuple[str, str, str]:
    base = settings.frontend_url.rstrip("/")
    return (
        f"{base}/payments/{payment_id}/success?intent={{PAYMENT_INTENT_ID}}",
        f"{base}/payments/{payment_id}/cancel?intent={{PAYMENT_INTENT_ID}}",
        f"{base}/payments/{payment_id}/failure?intent={{PAYMENT_INTENT_ID}}",
    )


@router.get("/accounts")
async def ziina_accounts(_: User = Depends(require_organizer_or_admin)) -> list[dict]:
    """Ziina accounts to choose from for a game: numbers and names, no keys."""
    return [{"no": a.no, "title": a.title} for a in settings.pay_accounts]


@router.get("/links")
async def payment_links(
    _: User = Depends(require_organizer_or_admin), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    """Payment links used in earlier games, to pick one in the game form."""
    return await recent_links(db)


class PaidClaim(BaseModel):
    tournament_id: int


@router.post("/paid-by-link")
async def paid_by_link(
    body: PaidClaim,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """«Я оплатил» in the app: an admin is asked to confirm."""
    return await _about_the_fee(db, body, current_user, receipts.claim)


@router.post("/pay-in-cash")
async def pay_in_cash(
    body: PaidClaim,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """«Наличными на месте» in the app, for a game that has a payment link."""
    return await _about_the_fee(db, body, current_user, receipts.pay_in_cash)


async def _about_the_fee(db: AsyncSession, body: PaidClaim, player: User, action: Callable) -> dict:
    tournament = await db.get(Tournament, body.tournament_id)
    if tournament is None:
        raise HTTPException(status_code=404, detail=tr("Турнир не найден"))
    try:
        outcome = await action(db, player, tournament)
    except receipts.ReceiptError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"text": outcome.text}


# ── Free games ─────────────────────────────────────────────────


@router.get("/free-games")
async def my_free_games(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> dict:
    """The player's unused free games by term, and the games already covered by one."""
    used = await db.scalars(
        select(AccountingEntry.tournament_id).where(
            AccountingEntry.player_id == current_user.id,
            AccountingEntry.free_grant_id.is_not(None),
            AccountingEntry.deleted_at.is_(None),
        )
    )
    return {
        "grants": [
            {"left": left, "valid_until": g.valid_until}
            for g, left in await grants_left(db, [current_user.id])
            if left and (g.valid_until is None or g.valid_until >= today())
        ],
        "used_for": list(used),
    }


class FreeGameBody(BaseModel):
    tournament_id: int


@router.post("/free-game")
async def pay_with_free_game(
    body: FreeGameBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """The player covers their own fee with a free game."""
    tournament = await db.get(Tournament, body.tournament_id)
    if tournament is None:
        raise HTTPException(status_code=404, detail=tr("Турнир не найден"))
    await lock_book(db, tournament.id)  # leaving takes the same lock
    place = await db.scalar(
        select(TournamentParticipant.status).where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == current_user.id,
        )
    )
    if place != ParticipantStatus.confirmed.value:
        raise HTTPException(status_code=409, detail=tr("Сначала запишитесь на турнир"))
    try:
        await use_free_game(
            db, tournament=tournament, player=current_user, actor_id=current_user.id
        )
    except FreeGameError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await edit_tournament_pay_dm_to_paid(
        db, user_id=current_user.id, tournament_id=tournament.id
    )
    return {"ok": True}


# ── Create payment ─────────────────────────────────────────────

@router.post("/create", response_model=CreatePaymentResponse)
async def create_payment(
    body: CreatePaymentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CreatePaymentResponse:
    """Initiate payment for a booking.

    Wallet-first: if balance is enough, debit it and confirm the booking
    immediately. Otherwise create a Ziina Payment Intent.
    """
    row = (await db.execute(
        text(
            "SELECT id, total_price, currency, status, organizer_id "
            "FROM bookings WHERE id = :bid"
        ),
        {"bid": body.booking_id},
    )).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Booking not found")
    if row["status"] != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Booking status is '{row['status']}', expected 'pending'",
        )
    if current_user.id != row["organizer_id"]:
        raise HTTPException(status_code=403, detail="Only the booking organizer can pay")

    await one_checkout_at_a_time(db, f"booking-payment:{body.booking_id}")
    # Reuse any existing non-terminal payment for this booking
    open_payments = (await db.scalars(
        select(Payment)
        .where(Payment.booking_id == body.booking_id, Payment.status.in_(OPEN_STATUSES))
        .order_by(Payment.id.desc())
    )).all()
    for existing in open_payments:
        try:
            existing = await sync_payment(db, existing.id)
        except ZiinaError:
            logger.warning("Ziina probe failed for payment %s", existing.id)
        if existing.status == PaymentStatus.failed:
            continue
        if existing.status not in OPEN_STATUSES:
            await db.commit()  # keep what sync_payment did
            raise HTTPException(status_code=409, detail="Booking payment is already processed")
        if existing.redirect_url and is_fresh(existing):
            return CreatePaymentResponse(
                payment_id=existing.id,
                ziina_intent_id=existing.ziina_intent_id,
                redirect_url=existing.redirect_url,
                amount=existing.amount,
                currency=existing.currency,
            )
        existing.status = PaymentStatus.cancelled

    amount_fils = round(row["total_price"] * 100)
    user_id = current_user.id

    await get_or_create_wallet(db, user_id)
    if await get_balance(db, user_id) >= amount_fils:
        await debit_wallet(
            db, user_id, amount_fils,
            tx_type=TransactionType.booking_debit,
            reference_type="booking",
            reference_id=body.booking_id,
            description=f"Payment for booking #{body.booking_id}",
        )

        payment = Payment(
            booking_id=body.booking_id,
            ziina_intent_id=f"wallet-{body.booking_id}",
            amount=amount_fils,
            currency=row["currency"],
            status=PaymentStatus.completed,
            paid_at=datetime.now(UTC),
        )
        db.add(payment)
        await db.execute(
            text(
                "UPDATE bookings SET status = 'confirmed', "
                "payment_method = 'wallet', payment_id = :pid, "
                "updated_at = NOW() "
                "WHERE id = :bid AND status = 'pending'"
            ),
            {"pid": f"wallet-{body.booking_id}", "bid": body.booking_id},
        )
        await db.flush()

        logger.info("Booking %s paid from wallet (user %s)", body.booking_id, user_id)
        return CreatePaymentResponse(
            payment_id=payment.id,
            ziina_intent_id=payment.ziina_intent_id,
            redirect_url="",
            amount=amount_fils,
            currency=row["currency"],
        )

    # Not enough balance → Ziina
    if not settings.card_payments_ready:
        raise HTTPException(status_code=503, detail=tr("Оплата картой сейчас недоступна"))
    account_no = settings.ziina_ready[0].no
    payment = Payment(
        booking_id=body.booking_id,
        user_id=user_id,
        ziina_intent_id=f"pending-{uuid4()}",
        ziina_account=account_no,
        amount=amount_fils,
        currency=CURRENCY,
        status=PaymentStatus.created,
    )
    db.add(payment)
    await db.flush()

    success_url, cancel_url, failure_url = _build_redirect_urls(payment.id)
    try:
        intent = await client_for(account_no).create_payment_intent(
            amount=amount_fils,
            currency=CURRENCY,
            message=f"PadelBook booking #{body.booking_id}",
            success_url=success_url,
            cancel_url=cancel_url,
            failure_url=failure_url,
            expires_at=intent_expiry(),
        )
    except ZiinaError as e:
        await db.rollback()
        logger.error("Ziina intent creation failed for booking %s: %s", body.booking_id, e)
        raise HTTPException(status_code=502, detail=f"Payment provider error: {e}")

    payment.ziina_intent_id = intent["id"]
    payment.redirect_url = intent.get("redirect_url")
    payment.ziina_raw_status = intent.get("status")
    await db.flush()

    return CreatePaymentResponse(
        payment_id=payment.id,
        ziina_intent_id=intent["id"],
        redirect_url=intent.get("redirect_url", ""),
        amount=amount_fils,
        currency=row["currency"],
    )


# ── Webhook ────────────────────────────────────────────────────

@router.post("/webhook")
@router.post("/webhook/{account_no}")
async def ziina_webhook(
    request: Request,
    account_no: int = 1,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Every Ziina account has its own address here and its own secret."""
    account = next((a for a in settings.ziina_accounts if a.no == account_no and a.api_key), None)
    if account is None:
        raise HTTPException(status_code=404, detail="Not found")
    body = await request.body()
    signature = request.headers.get("X-Hmac-Signature", "")

    if not _verify_webhook_signature(body, signature, account.webhook_secret):
        logger.warning("Webhook HMAC verification failed")
        raise HTTPException(status_code=401, detail="Invalid signature")

    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "")
    if settings.environment == "production":
        # The last address was added by our own proxy, the ones before it by the sender.
        real_ip = client_ip.split(",")[-1].strip()
        if real_ip not in ZIINA_WEBHOOK_IPS:
            logger.warning("Webhook BLOCKED from unknown IP: %s", real_ip)
            raise HTTPException(status_code=403, detail="Forbidden")

    payload = await request.json()
    event = payload.get("event", "")
    data = payload.get("data", {})

    logger.info(
        "Webhook received: event=%s intent=%s status=%s",
        event, data.get("id"), data.get("status"),
    )

    if event == "refund.status.updated":
        return await _refund_updated(db, data, account_no)
    if event != "payment_intent.status.updated":
        return {"status": "ignored", "event": event}

    intent_id = data.get("id")
    if not intent_id:
        raise HTTPException(status_code=400, detail="Missing payment intent id")

    payment = (await db.execute(
        select(Payment).where(
            Payment.ziina_intent_id == intent_id, Payment.ziina_account == account_no
        )
    )).scalar_one_or_none()

    if not payment:
        logger.warning("Webhook for unknown intent: %s", intent_id)
        raise HTTPException(status_code=404, detail="Payment not found")

    # The event only says «look again»: the state itself is asked from Ziina.
    try:
        payment = await sync_payment(db, payment.id)
    except ZiinaError as e:
        # Not 200: Ziina will send the event again.
        raise HTTPException(status_code=502, detail="Payment provider is not available") from e
    return {"status": "processed", "payment_status": payment.status.value}


async def _booking_owner(db: AsyncSession, payment: Payment) -> int | None:
    return await db.scalar(
        text("SELECT organizer_id FROM bookings WHERE id = :bid"), {"bid": payment.booking_id}
    )


# ── Status poll ────────────────────────────────────────────────

@router.get("/{payment_id}/status", response_model=PaymentStatusResponse)
async def get_payment_status(
    payment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentStatusResponse:
    payment = (await db.execute(
        select(Payment).where(Payment.id == payment_id)
    )).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    owner_id = payment.user_id or await _booking_owner(db, payment)
    if current_user.id != owner_id:
        raise HTTPException(status_code=403, detail="Access denied")

    if payment.status in OPEN_STATUSES:
        try:
            payment = await sync_payment(db, payment.id)
        except ZiinaError:
            logger.warning(
                "Ziina get_payment_intent failed for %s — returning cached state",
                payment.ziina_intent_id,
            )

    return PaymentStatusResponse(
        payment_id=payment.id,
        booking_id=payment.booking_id,
        tournament_id=payment.tournament_id,
        ziina_intent_id=payment.ziina_intent_id,
        status=payment.status,
        amount=payment.amount,
        currency=payment.currency,
        paid_at=payment.paid_at,
        error_message=payment.error_message,
        created_at=payment.created_at,
    )


# ── Cancel booking → wallet credit ─────────────────────────────

@router.post("/cancel")
async def cancel_and_credit_wallet(
    body: RefundRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    payment = (await db.execute(
        select(Payment).where(Payment.id == body.payment_id).with_for_update()
    )).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != PaymentStatus.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel payment in status '{payment.status.value}'",
        )

    booking_row = (await db.execute(
        text("SELECT organizer_id FROM bookings WHERE id = :bid"),
        {"bid": payment.booking_id},
    )).mappings().first()
    if not booking_row:
        raise HTTPException(status_code=404, detail="Booking not found")
    if current_user.id != booking_row["organizer_id"]:
        raise HTTPException(status_code=403, detail="Only the booking organizer can cancel")

    credit_amount = min(body.amount, payment.amount) if body.amount else payment.amount
    if credit_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid credit amount")

    await credit_wallet(
        db, booking_row["organizer_id"], credit_amount,
        tx_type=TransactionType.cancellation_credit,
        reference_type="booking",
        reference_id=payment.booking_id,
        description=f"Cancellation of booking #{payment.booking_id}",
    )

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
    await db.execute(
        text(
            "UPDATE bookings SET status = 'cancelled', updated_at = NOW() "
            "WHERE id = :bid"
        ),
        {"bid": payment.booking_id},
    )

    logger.info(
        "Booking %s cancelled, %s fils credited to user %s wallet",
        payment.booking_id, credit_amount, booking_row["organizer_id"],
    )
    return {
        "status": "cancelled",
        "credited_amount": credit_amount,
        "payment_id": payment.id,
        "booking_id": payment.booking_id,
    }


# ── Refund to card (admin) ─────────────────────────────────────

@router.post("/refund", response_model=RefundResponse)
async def refund_to_card(
    body: RefundRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    payment = (await db.execute(
        select(Payment).where(Payment.id == body.payment_id)
    )).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != PaymentStatus.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot refund payment in status '{payment.status.value}'",
        )
    if payment.tournament_id is not None:  # books first, then the payment
        await lock_book(db, payment.tournament_id)
    await db.refresh(payment, with_for_update=True)
    if payment.status != PaymentStatus.completed:
        raise HTTPException(status_code=409, detail="The payment has just been returned")
    if payment.ziina_intent_id.startswith("wallet-"):
        raise HTTPException(
            status_code=400,
            detail="Wallet payments cannot be refunded to card. Use /cancel instead.",
        )
    if payment.ziina_intent_id.startswith("receipt-"):
        raise HTTPException(
            status_code=400,
            detail="Paid by the link: return it in the Ziina app or to the balance",
        )

    by_card = card_part(payment)
    refund_amount = min(body.amount, by_card) if body.amount is not None else by_card
    if refund_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid refund amount")

    if payment.tournament_id is not None and refund_amount != by_card:
        raise HTTPException(status_code=400, detail="An entry fee is refunded in full")

    # The same refund asked again (a double tap, a lost answer) gets the same id.
    refund_id = str(uuid5(NAMESPACE_URL, f"ziina-refund:{payment.ziina_intent_id}:{refund_amount}"))
    try:
        result = await client_for(payment.ziina_account).create_refund(
            refund_id, payment.ziina_intent_id, refund_amount, payment.currency
        )
    except ZiinaError as e:
        raise HTTPException(status_code=502, detail=f"Refund failed: {e}")
    if result.get("status") not in ("completed", "pending"):
        raise HTTPException(status_code=502, detail="Refund failed: declined by Ziina")

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
    if result["status"] == "pending":
        payment.ziina_raw_status = REFUND_PENDING
    if payment.tournament_id is not None and payment.user_id is not None:
        await remove_payment_fees(db, payment, admin.id)
    if payment.wallet_amount:
        await credit_wallet(
            db, payment.user_id, payment.wallet_amount,
            tx_type=TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=payment.tournament_id,
            description=f"Balance part of refunded payment #{payment.id}",
        )
    if payment.booking_id is not None:
        await db.execute(
            text(
                "UPDATE bookings SET status = 'cancelled', updated_at = NOW() "
                "WHERE id = :bid"
            ),
            {"bid": payment.booking_id},
        )

    return RefundResponse(
        payment_id=payment.id,
        refund_id=result.get("id", refund_id),
        amount=refund_amount,
        status="refunded" if result["status"] == "completed" else "pending",
    )


async def _refund_updated(db: AsyncSession, data: dict, account_no: int) -> dict:
    """A refund we reported as on its way has ended."""
    refund_id = data.get("id")
    if not refund_id:
        raise HTTPException(status_code=400, detail="Missing refund id")
    try:
        refund = await client_for(account_no).get_refund(refund_id)
    except ZiinaError as e:
        raise HTTPException(status_code=502, detail="Payment provider is not available") from e
    payment = await db.scalar(
        select(Payment)
        .where(
            Payment.ziina_intent_id == refund.get("payment_intent_id"),
            Payment.ziina_account == account_no,
        )
        .with_for_update()
    )
    if not payment or payment.ziina_raw_status != REFUND_PENDING:
        return {"status": "ignored"}
    if refund.get("status") == "completed":
        payment.ziina_raw_status = "refund_completed"
    elif refund.get("status") == "failed":
        payment.ziina_raw_status = "refund_failed"
        payment.error_message = "Ziina declined the refund, the money went to the balance"
        logger.error("Refund of payment %s was declined by Ziina", payment.id)
        owner_id = payment.user_id or await _booking_owner(db, payment)
        booking = payment.booking_id is not None
        await keep_on_balance(
            db, payment, owner_id,
            TransactionType.cancellation_credit if booking
            else TransactionType.tournament_refund_credit,
            "booking" if booking else "tournament",
            payment.booking_id if booking else payment.tournament_id,
            int(refund.get("amount") or 0),
        )
    return {"status": "processed"}


# ── Tournament checkout ────────────────────────────────────────


class TournamentCheckoutBody(BaseModel):
    tournament_id: int
    amount: int  # what the player saw; the price itself comes from the tournament
    tournament_code: str = ""


@router.post("/tournament-checkout")
async def tournament_checkout(
    body: TournamentCheckoutBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        return await _tournament_checkout_impl(body, current_user, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("tournament-checkout crashed")
        detail = (
            f"{type(e).__name__}: {e}"
            if settings.environment == "development"
            else "Payment processing error"
        )
        raise HTTPException(status_code=500, detail=detail)


async def _tournament_checkout_impl(
    body: TournamentCheckoutBody,
    current_user: User,
    db: AsyncSession,
) -> dict:
    user_id = current_user.id

    tournament = await db.get(Tournament, body.tournament_id)
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    expected_fils = player_price_fils(tournament, user_id)
    account_no = game_account(tournament)
    if not expected_fils:
        raise HTTPException(status_code=409, detail=tr("За эту игру платить не нужно"))
    if body.amount != expected_fils:
        raise HTTPException(
            status_code=400,
            detail=f"Amount mismatch: expected {expected_fils} fils, got {body.amount}",
        )

    if tournament.status == TournamentStatus.cancelled:
        raise HTTPException(status_code=409, detail=tr("Игра отменена, платить за неё не нужно"))

    await one_checkout_at_a_time(db, f"tournament-payment:{tournament.id}:{user_id}")

    # The organizer may have already got a part of the fee, or all of it, in cash.
    amount_fils = await fee_left(db, tournament, user_id)

    await get_or_create_wallet(db, user_id)
    payments = (await db.scalars(
        select(Payment)
        .where(
            Payment.tournament_id == body.tournament_id,
            Payment.user_id == user_id,
            Payment.status.in_([*OPEN_STATUSES, PaymentStatus.completed]),
        )
        .order_by(Payment.id)
    )).all()

    for existing in payments:
        if existing.status == PaymentStatus.completed:
            if amount_fils:  # the price was raised after this payment
                continue
            return {"status": "already_paid", "payment_id": existing.id, "redirect_url": ""}

        try:
            existing = await sync_payment(db, existing.id)
        except ZiinaError:
            logger.warning(
                "Ziina probe failed for existing intent %s; reusing cached state",
                existing.ziina_intent_id,
            )
        if existing.status not in OPEN_STATUSES:
            # Keep it whatever happens next, and look at the fee and the balance afresh.
            await db.commit()
            return await _tournament_checkout_impl(body, current_user, db)
        from_balance = min(await get_balance(db, user_id), amount_fils)
        if (
            amount_fils
            and existing.redirect_url
            and is_fresh(existing)
            and (existing.amount, existing.wallet_amount, existing.ziina_account)
            == (amount_fils, from_balance, account_no)
        ):
            return {
                "status": "ok",
                "payment_id": existing.id,
                "redirect_url": existing.redirect_url,
            }
        # Out of date. If it still gets paid, sync_payment decides where the money goes.
        existing.status = PaymentStatus.cancelled
        await db.flush()

    if not amount_fils:
        return {"status": "already_paid", "payment_id": None, "redirect_url": ""}

    place = await db.scalar(
        select(TournamentParticipant.status).where(
            TournamentParticipant.tournament_id == body.tournament_id,
            TournamentParticipant.user_id == user_id,
        )
    )
    if place not in (ParticipantStatus.confirmed.value, ParticipantStatus.invited.value):
        raise HTTPException(status_code=409, detail=tr("Сначала запишитесь на турнир"))

    wallet_apply = min(await get_balance(db, user_id), amount_fils)
    card_amount = amount_fils - wallet_apply

    if wallet_apply >= amount_fils:
        if place != ParticipantStatus.confirmed.value:
            raise HTTPException(status_code=409, detail=tr("Сначала запишитесь на турнир"))
        try:
            payment, new = await pay_fee_from_balance(
                db, tournament_id=body.tournament_id, player=current_user, amount=expected_fils,
                actor_id=user_id, currency=CURRENCY,
            )
        except BalanceError as e:
            raise HTTPException(status_code=409, detail=str(e))
        if not new:
            return {"status": "already_paid", "payment_id": payment.id, "redirect_url": ""}
        await edit_tournament_pay_dm_to_paid(
            db, user_id=user_id, tournament_id=body.tournament_id
        )

        logger.info("Tournament %s paid from wallet (user %s)", body.tournament_id, user_id)
        return {
            "status": "paid_from_wallet",
            "payment_id": payment.id,
            "redirect_url": "",
        }

    logger.info(
        "Tournament %s partial: wallet_apply=%s card_amount=%s (user %s)",
        body.tournament_id, wallet_apply, card_amount, user_id,
    )

    if account_no not in {a.no for a in settings.ziina_ready}:
        raise HTTPException(status_code=503, detail=tr("Оплата картой сейчас недоступна"))
    temp_intent_id = f"pending-{uuid4()}"
    payment = Payment(
        tournament_id=body.tournament_id,
        user_id=user_id,
        ziina_intent_id=temp_intent_id,
        ziina_account=account_no,
        amount=amount_fils,
        wallet_amount=wallet_apply,
        currency=CURRENCY,
        status=PaymentStatus.created,
    )
    db.add(payment)
    await db.flush()

    base = settings.frontend_url.rstrip("/")
    qs_parts = [f"tournament_id={body.tournament_id}"]
    if body.tournament_code:
        qs_parts.append(f"tournament={body.tournament_code}")
    qs = "&".join(qs_parts)

    try:
        intent = await client_for(account_no).create_payment_intent(
            amount=card_amount,
            currency=CURRENCY,
            message=f"PadelBook tournament #{body.tournament_id}",
            success_url=f"{base}/payments/{payment.id}/success?intent={{PAYMENT_INTENT_ID}}&{qs}",
            cancel_url=f"{base}/payments/{payment.id}/cancel?intent={{PAYMENT_INTENT_ID}}&{qs}",
            failure_url=f"{base}/payments/{payment.id}/failure?intent={{PAYMENT_INTENT_ID}}&{qs}",
            expires_at=intent_expiry(),
        )
    except ZiinaError as e:
        await db.rollback()
        raise HTTPException(status_code=502, detail=f"Payment provider error: {e}")

    payment.ziina_intent_id = intent["id"]
    payment.redirect_url = intent.get("redirect_url")
    payment.ziina_raw_status = intent.get("status")
    await db.flush()

    return {
        "status": "ok",
        "payment_id": payment.id,
        "redirect_url": intent.get("redirect_url", ""),
    }


# ── Tournament refund (user leaves paid tournament) ────────────


class TournamentRefundBody(BaseModel):
    tournament_id: int


@router.post("/tournament-refund")
async def tournament_refund_to_wallet(
    body: TournamentRefundBody,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        return await _tournament_refund_impl(body, current_user, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("tournament-refund crashed")
        detail = (
            f"{type(e).__name__}: {e}"
            if settings.environment == "development"
            else "Refund processing error"
        )
        raise HTTPException(status_code=500, detail=detail)


async def _tournament_refund_impl(
    body: TournamentRefundBody,
    current_user: User,
    db: AsyncSession,
) -> dict:
    """Kept for app versions that ask for the refund before leaving; the leave
    endpoint does it itself now."""
    tournament = await db.get(Tournament, body.tournament_id)
    credited = (
        (await refund_on_leave(db, tournament, current_user.id, leaving=False)).credited
        if tournament else 0
    )
    return {
        "status": "refunded_to_wallet" if credited else "no_refund",
        "credited": credited,
        "currency": "AED",
    }


# ── Test checkout ──────────────────────────────────────────────


class TestCheckoutBody(BaseModel):
    tournament_code: str = ""


@router.post("/test-checkout")
async def test_checkout(
    body: TestCheckoutBody, _: User = Depends(require_admin)
) -> dict:
    """Direct Ziina test intent, for admins. Only when ziina_test_mode=True."""
    if not settings.ziina_test_mode:
        raise HTTPException(status_code=403, detail="Test checkout only available in test mode")

    base = settings.frontend_url.rstrip("/")
    qs_extra = f"&tournament={body.tournament_code}" if body.tournament_code else ""

    try:
        result = await client_for(1).create_payment_intent(
            amount=500,
            currency="AED",
            message="PadelBook test payment (5 AED)",
            success_url=f"{base}/payments/test/success?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
            cancel_url=f"{base}/payments/test/cancel?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
            failure_url=f"{base}/payments/test/failure?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
            expires_at=intent_expiry(),
        )
    except ZiinaError as e:
        raise HTTPException(status_code=502, detail=f"Ziina error: {e}")

    return {
        "status": "ok",
        "intent_id": result.get("id"),
        "redirect_url": result.get("redirect_url"),
        "amount": "5.00 AED (test)",
        "test_card": "4242 4242 4242 4242",
    }
