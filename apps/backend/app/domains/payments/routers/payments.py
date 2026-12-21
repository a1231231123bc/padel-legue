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
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.domains.payments.models.payment import Payment, PaymentStatus
from app.domains.payments.models.wallet import TransactionType
from app.domains.payments.schemas.payment import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    PaymentStatusResponse,
    RefundRequest,
    RefundResponse,
)
from app.domains.payments.services.post_payment import (
    edit_tournament_pay_dm_to_paid,
)
from app.domains.payments.services.refunds import refund_participant_to_wallet
from app.domains.payments.services.wallet import (
    credit_wallet,
    debit_wallet,
    get_balance,
    get_or_create_wallet,
)
from app.domains.payments.services.ziina import ZiinaError, ziina_client
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()

ZIINA_STATUS_MAP: dict[str, PaymentStatus] = {
    "requires_payment_instrument": PaymentStatus.requires_payment,
    "requires_user_action": PaymentStatus.requires_action,
    "pending": PaymentStatus.pending,
    "completed": PaymentStatus.completed,
    "failed": PaymentStatus.failed,
    "canceled": PaymentStatus.cancelled,
}

ZIINA_WEBHOOK_IPS = {"3.29.184.186", "3.29.190.95", "20.233.47.127"}


def _verify_webhook_signature(body: bytes, signature: str) -> bool:
    if not settings.ziina_webhook_secret:
        # Fail closed: only a literal development environment may skip the
        # signature. Any other value (production, staging, a typo) rejects.
        if not settings.is_development:
            logger.error("ZIINA_WEBHOOK_SECRET not set — rejecting webhook")
            return False
        logger.warning("ZIINA_WEBHOOK_SECRET not set — skipping HMAC verification (dev only)")
        return True
    expected = hmac.new(
        settings.ziina_webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def _require_bookings_enabled() -> None:
    """Court booking is switched off (BOOKINGS_ENABLED=false) until rebuilt."""
    if not settings.bookings_enabled:
        raise HTTPException(status_code=404, detail="Court booking is not available")


def _client_ip(request: Request) -> str:
    """Address of the peer as seen by our own reverse proxy.

    ``X-Forwarded-For`` is ``client, proxy1, …``: everything left of the
    last hop is supplied by the caller and can be forged, so only the
    right-most entry (appended by our proxy) is trusted.
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    if hops:
        return hops[-1]
    return request.client.host if request.client else ""


def _build_redirect_urls(payment_id: int) -> tuple[str, str, str]:
    base = settings.frontend_url.rstrip("/")
    return (
        f"{base}/payments/{payment_id}/success?intent={{PAYMENT_INTENT_ID}}",
        f"{base}/payments/{payment_id}/cancel?intent={{PAYMENT_INTENT_ID}}",
        f"{base}/payments/{payment_id}/failure?intent={{PAYMENT_INTENT_ID}}",
    )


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
    _require_bookings_enabled()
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

    # Reuse any existing non-terminal payment for this booking
    existing = (await db.execute(
        select(Payment).where(
            Payment.booking_id == body.booking_id,
            Payment.status.in_([
                PaymentStatus.created,
                PaymentStatus.requires_payment,
                PaymentStatus.requires_action,
                PaymentStatus.pending,
            ]),
        )
    )).scalar_one_or_none()
    if existing:
        return CreatePaymentResponse(
            payment_id=existing.id,
            ziina_intent_id=existing.ziina_intent_id,
            redirect_url=existing.redirect_url or "",
            amount=existing.amount,
            currency=existing.currency,
        )

    amount_fils = int(row["total_price"] * 100)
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
    payment = Payment(
        booking_id=body.booking_id,
        ziina_intent_id="pending",
        amount=amount_fils,
        currency=row["currency"],
        status=PaymentStatus.created,
    )
    db.add(payment)
    await db.flush()

    success_url, cancel_url, failure_url = _build_redirect_urls(payment.id)
    try:
        intent = await ziina_client.create_payment_intent(
            amount=amount_fils,
            currency=row["currency"],
            message=f"PadelBook booking #{body.booking_id}",
            success_url=success_url,
            cancel_url=cancel_url,
            failure_url=failure_url,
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
async def ziina_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    body = await request.body()
    signature = request.headers.get("X-Hmac-Signature", "")

    if not _verify_webhook_signature(body, signature):
        logger.warning("Webhook HMAC verification failed")
        raise HTTPException(status_code=401, detail="Invalid signature")

    real_ip = _client_ip(request)
    if real_ip and not settings.is_development:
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

    if event != "payment_intent.status.updated":
        return {"status": "ignored", "event": event}

    intent_id = data.get("id")
    if not intent_id:
        raise HTTPException(status_code=400, detail="Missing payment intent id")

    # Row lock: the webhook and the client's status poll can process the same
    # intent at the same moment; without it both would run the completion
    # side-effects (wallet debit, DM edit).
    payment = (await db.execute(
        select(Payment).where(Payment.ziina_intent_id == intent_id).with_for_update()
    )).scalar_one_or_none()

    if not payment:
        logger.warning("Webhook for unknown intent: %s", intent_id)
        raise HTTPException(status_code=404, detail="Payment not found")

    if payment.status in (PaymentStatus.completed, PaymentStatus.refunded):
        logger.info("Payment %s already in terminal state %s, skipping", payment.id, payment.status)
        return {"status": "already_processed"}

    ziina_status = data.get("status", "")
    new_status = ZIINA_STATUS_MAP.get(ziina_status)

    if not new_status:
        logger.warning("Unknown Ziina status: %s", ziina_status)
        return {"status": "unknown_ziina_status"}

    payment.status = new_status
    payment.ziina_raw_status = ziina_status
    payment.fee_amount = data.get("fee_amount")
    payment.tip_amount = data.get("tip_amount")

    if data.get("latest_error"):
        payment.error_message = (data.get("latest_error") or {}).get("message")

    if new_status == PaymentStatus.completed:
        await _handle_payment_completed(db, payment, intent_id)
    elif new_status == PaymentStatus.failed:
        await _handle_payment_failed(db, payment, data)
    elif new_status == PaymentStatus.cancelled:
        await _handle_payment_cancelled(db, payment)

    return {"status": "processed", "payment_status": payment.status.value}


async def _handle_payment_completed(
    db: AsyncSession, payment: Payment, intent_id: str
) -> None:
    payment.paid_at = datetime.now(UTC)

    if payment.booking_id is not None:
        await db.execute(
            text(
                "UPDATE bookings SET status = 'confirmed', "
                "payment_method = 'ziina', payment_id = :intent_id, "
                "updated_at = NOW() "
                "WHERE id = :bid AND status = 'pending'"
            ),
            {"intent_id": intent_id, "bid": payment.booking_id},
        )
        logger.info("Booking %s confirmed via payment %s", payment.booking_id, payment.id)

    if payment.tournament_id is not None and payment.user_id is not None:
        accepted = await _settle_tournament_payment(db, payment)
        if accepted:
            await edit_tournament_pay_dm_to_paid(
                db, user_id=payment.user_id, tournament_id=payment.tournament_id
            )


async def _settle_tournament_payment(db: AsyncSession, payment: Payment) -> bool:
    """Finish a tournament payment whose card part Ziina just confirmed.

    A split payment is ``wallet_amount`` from the wallet plus the rest by
    card. The wallet part is taken here, on success. It is all-or-nothing:
    when the tournament can no longer be paid for (cancelled / finished) or
    the wallet no longer holds the promised part (it was spent on another
    checkout meanwhile), the card money that did arrive is credited to the
    wallet and the payment is closed as ``refunded`` — the player loses
    nothing and simply pays again. Returns True when the payment stands.
    """
    card_amount = max(0, payment.amount - (payment.wallet_amount or 0))

    t_status = (await db.execute(
        text("SELECT status::text FROM tournaments WHERE id = :tid"),
        {"tid": payment.tournament_id},
    )).scalar_one_or_none()
    payable = t_status in ("draft", "registration", "active")

    wallet_part = payment.wallet_amount or 0
    if payable and wallet_part > 0 and payment.wallet_debited_at is None:
        try:
            await debit_wallet(
                db,
                payment.user_id,
                wallet_part,
                TransactionType.tournament_debit,
                reference_type="tournament",
                reference_id=payment.tournament_id,
                description=f"Partial payment for tournament #{payment.tournament_id}",
            )
            payment.wallet_debited_at = datetime.now(UTC)
        except ValueError:
            # Balance is short: debit_wallet raised before writing anything.
            payable = False
            logger.warning(
                "Payment %s: wallet part %s no longer available (user %s)",
                payment.id, wallet_part, payment.user_id,
            )

    if payable:
        return True

    if card_amount > 0:
        await credit_wallet(
            db,
            payment.user_id,
            card_amount,
            TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=payment.tournament_id,
            description=(
                f"Оплата картой за турнир #{payment.tournament_id} зачислена на баланс"
            ),
        )
    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
    logger.info(
        "Payment %s not applicable (tournament status=%s): %s credited to wallet of user %s",
        payment.id, t_status, card_amount, payment.user_id,
    )
    return False


async def _handle_payment_failed(db: AsyncSession, payment: Payment, data: dict) -> None:
    payment.error_message = (data.get("latest_error") or {}).get("message", "Payment failed")
    if (
        payment.tournament_id is not None
        and payment.wallet_amount > 0
        and payment.wallet_debited_at is not None
    ):
        await credit_wallet(
            db,
            payment.user_id,
            payment.wallet_amount,
            TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=payment.tournament_id,
            description="Card payment failed, wallet portion refunded",
        )
        payment.wallet_debited_at = None  # released — never credit twice
        logger.info(
            "Refunded %s fils to wallet for failed tournament payment %s",
            payment.wallet_amount, payment.id,
        )


async def _handle_payment_cancelled(db: AsyncSession, payment: Payment) -> None:
    if payment.booking_id is not None:
        await db.execute(
            text(
                "UPDATE bookings SET status = 'cancelled', updated_at = NOW() "
                "WHERE id = :bid AND status = 'pending'"
            ),
            {"bid": payment.booking_id},
        )
    if (
        payment.tournament_id is not None
        and payment.wallet_amount > 0
        and payment.wallet_debited_at is not None
    ):
        await credit_wallet(
            db,
            payment.user_id,
            payment.wallet_amount,
            TransactionType.tournament_refund_credit,
            reference_type="tournament",
            reference_id=payment.tournament_id,
            description="Card payment cancelled, wallet portion refunded",
        )
        payment.wallet_debited_at = None  # released — never credit twice
        logger.info(
            "Refunded %s fils to wallet for cancelled tournament payment %s",
            payment.wallet_amount, payment.id,
        )


# ── Status poll ────────────────────────────────────────────────

@router.get("/{payment_id}/status", response_model=PaymentStatusResponse)
async def get_payment_status(
    payment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentStatusResponse:
    payment = (await db.execute(
        select(Payment).where(Payment.id == payment_id).with_for_update()
    )).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    owner_id = payment.user_id
    if owner_id is None and payment.booking_id is not None:
        # Booking payments carry no user_id — the booking organizer owns them.
        owner_id = (await db.execute(
            text("SELECT organizer_id FROM bookings WHERE id = :bid"),
            {"bid": payment.booking_id},
        )).scalar_one_or_none()
    is_admin = current_user.role in ("admin", "superadmin")
    if current_user.id != owner_id and not is_admin:
        raise HTTPException(status_code=403, detail="Access denied")

    if payment.status in (
        PaymentStatus.created,
        PaymentStatus.requires_payment,
        PaymentStatus.requires_action,
        PaymentStatus.pending,
    ):
        try:
            intent = await ziina_client.get_payment_intent(payment.ziina_intent_id)
            ziina_status = intent.get("status", "")
            mapped = ZIINA_STATUS_MAP.get(ziina_status)
            if mapped and mapped != payment.status:
                payment.status = mapped
                payment.ziina_raw_status = ziina_status
                if mapped == PaymentStatus.completed:
                    await _handle_payment_completed(db, payment, payment.ziina_intent_id)
                elif mapped == PaymentStatus.failed:
                    await _handle_payment_failed(db, payment, intent)
                elif mapped == PaymentStatus.cancelled:
                    await _handle_payment_cancelled(db, payment)
                await db.flush()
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
    _require_bookings_enabled()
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
        text(
            "SELECT organizer_id, status::text AS status, date, start_time "
            "FROM bookings WHERE id = :bid"
        ),
        {"bid": payment.booking_id},
    )).mappings().first()
    if not booking_row:
        raise HTTPException(status_code=404, detail="Booking not found")
    if current_user.id != booking_row["organizer_id"]:
        raise HTTPException(status_code=403, detail="Only the booking organizer can cancel")
    # No refund for a slot that has already been played.
    if booking_row["status"] != "confirmed":
        raise HTTPException(status_code=400, detail="Only a confirmed booking can be cancelled")
    starts_at = datetime.combine(booking_row["date"], booking_row["start_time"])
    if starts_at <= datetime.now(UTC).replace(tzinfo=None):
        raise HTTPException(status_code=400, detail="Booking has already started")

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
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    payment = (await db.execute(
        select(Payment).where(Payment.id == body.payment_id).with_for_update()
    )).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != PaymentStatus.completed:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot refund payment in status '{payment.status.value}'",
        )
    if payment.ziina_intent_id.startswith("wallet-"):
        raise HTTPException(
            status_code=400,
            detail="Wallet payments cannot be refunded to card. Use /cancel instead.",
        )

    refund_amount = min(body.amount, payment.amount) if body.amount else payment.amount
    if refund_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid refund amount")

    try:
        result = await ziina_client.create_refund(payment.ziina_intent_id, refund_amount)
    except ZiinaError as e:
        raise HTTPException(status_code=502, detail=f"Refund failed: {e}")

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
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
        refund_id=result.get("id", ""),
        amount=refund_amount,
        status="refunded",
    )


# ── Tournament checkout ────────────────────────────────────────


class TournamentCheckoutBody(BaseModel):
    tournament_id: int
    # Sent by older clients. It is only *checked* against the tournament's
    # price — the amount charged always comes from the database.
    amount: int | None = None
    # Ignored: the currency is a server setting (DEFAULT_CURRENCY).
    currency: str | None = None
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
            if settings.is_development
            else "Payment processing error"
        )
        raise HTTPException(status_code=500, detail=detail)


def _price_minor_units(format_settings: dict | None) -> int | None:
    """Participation price in minor units (kopecks / fils), or None if free."""
    fs = format_settings or {}
    raw = fs.get("participation_price")
    if raw is None:
        raw = fs.get("participation_price_aed")
    try:
        price = float(raw)
    except (TypeError, ValueError):
        return None
    if price <= 0:
        return None
    return round(price * 100)


async def _tournament_checkout_impl(
    body: TournamentCheckoutBody,
    current_user: User,
    db: AsyncSession,
) -> dict:
    user_id = current_user.id

    t_row = (await db.execute(
        text(
            "SELECT format_settings, status::text AS status, entry_code "
            "FROM tournaments WHERE id = :tid"
        ),
        {"tid": body.tournament_id},
    )).mappings().first()
    if not t_row:
        raise HTTPException(status_code=404, detail="Tournament not found")
    if t_row["status"] not in ("draft", "registration", "active"):
        raise HTTPException(status_code=400, detail="Tournament is closed for payments")

    amount_fils = _price_minor_units(t_row["format_settings"])
    if amount_fils is None:
        raise HTTPException(status_code=400, detail="This tournament is free")
    if body.amount is not None and body.amount != amount_fils:
        raise HTTPException(
            status_code=400,
            detail=f"Amount mismatch: expected {amount_fils} minor units, got {body.amount}",
        )
    currency = settings.default_currency
    entry_code = t_row["entry_code"]

    # Serialise this user's checkouts: the wallet row lock is held until the
    # request's transaction ends, so two parallel checkouts cannot both read
    # the same balance or both create a payment.
    await get_or_create_wallet(db, user_id, for_update=True)

    existing_rows = (await db.execute(
        select(Payment).where(
            Payment.tournament_id == body.tournament_id,
            Payment.user_id == user_id,
            Payment.status.in_([
                PaymentStatus.created,
                PaymentStatus.requires_payment,
                PaymentStatus.requires_action,
                PaymentStatus.pending,
                PaymentStatus.completed,
            ]),
        ).with_for_update()
    )).scalars().all()

    for existing in existing_rows:
        if existing.status == PaymentStatus.completed:
            return {
                "status": "already_paid",
                "payment_id": existing.id,
                "redirect_url": "",
            }

    for existing in existing_rows:
        if existing.redirect_url and not existing.ziina_intent_id.startswith("pending-"):
            ziina_status = None
            try:
                ziina_status = await ziina_client.get_payment_intent(existing.ziina_intent_id)
                mapped = ZIINA_STATUS_MAP.get(ziina_status.get("status", ""))
                if mapped == PaymentStatus.completed:
                    # The webhook was missed. Run the *same* completion path
                    # the webhook runs, so the wallet part is debited too.
                    existing.status = PaymentStatus.completed
                    existing.ziina_raw_status = ziina_status.get("status")
                    await _handle_payment_completed(db, existing, existing.ziina_intent_id)
                    await db.flush()
                    if existing.status == PaymentStatus.completed:
                        logger.info(
                            "Payment %s was completed on Ziina (missed webhook)", existing.id
                        )
                        return {
                            "status": "already_paid",
                            "payment_id": existing.id,
                            "redirect_url": "",
                        }
                    continue  # converted to wallet credit — start a fresh checkout
                if mapped in (PaymentStatus.failed, PaymentStatus.cancelled):
                    existing.status = mapped
                    await db.flush()
                    continue
            except ZiinaError:
                logger.warning(
                    "Ziina probe failed for existing intent %s; reusing cached state",
                    existing.ziina_intent_id,
                )

            balance = await get_balance(db, user_id)
            wallet_apply = min(balance, amount_fils) if balance > 0 else 0
            card_amount = amount_fils - wallet_apply
            ziina_amount = ziina_status.get("amount") if ziina_status else None
            stale = (
                existing.amount != amount_fils
                or existing.wallet_amount != wallet_apply
                or (ziina_amount is not None and ziina_amount != card_amount)
            )
            if stale:
                existing.status = PaymentStatus.cancelled
                await db.flush()
                logger.info(
                    "Existing intent no longer matches price/balance, cancelled payment %s (user %s)",
                    existing.id, user_id,
                )
                continue
            return {
                "status": "ok",
                "payment_id": existing.id,
                "redirect_url": existing.redirect_url,
            }

        existing.status = PaymentStatus.cancelled
        await db.flush()

    balance = await get_balance(db, user_id)
    wallet_apply = min(balance, amount_fils) if balance > 0 else 0
    card_amount = amount_fils - wallet_apply

    if wallet_apply >= amount_fils:
        await debit_wallet(
            db, user_id, amount_fils,
            tx_type=TransactionType.tournament_debit,
            reference_type="tournament",
            reference_id=body.tournament_id,
            description=f"Payment for tournament #{body.tournament_id}",
        )

        payment = Payment(
            tournament_id=body.tournament_id,
            user_id=user_id,
            ziina_intent_id=f"wallet-tournament-{body.tournament_id}-{user_id}-{uuid4().hex[:8]}",
            amount=amount_fils,
            wallet_amount=amount_fils,
            wallet_debited_at=datetime.now(UTC),
            currency=currency,
            status=PaymentStatus.completed,
            paid_at=datetime.now(UTC),
        )
        db.add(payment)
        await db.flush()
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

    temp_intent_id = f"pending-{uuid4()}"
    payment = Payment(
        tournament_id=body.tournament_id,
        user_id=user_id,
        ziina_intent_id=temp_intent_id,
        amount=amount_fils,
        wallet_amount=wallet_apply,
        currency=currency,
        status=PaymentStatus.created,
    )
    db.add(payment)
    await db.flush()

    base = settings.frontend_url.rstrip("/")
    qs = f"tournament_id={body.tournament_id}&tournament={entry_code}"

    try:
        intent = await ziina_client.create_payment_intent(
            amount=card_amount,
            currency=currency,
            message=f"PadelBook tournament #{body.tournament_id}",
            success_url=f"{base}/payments/{payment.id}/success?intent={{PAYMENT_INTENT_ID}}&{qs}",
            cancel_url=f"{base}/payments/{payment.id}/cancel?intent={{PAYMENT_INTENT_ID}}&{qs}",
            failure_url=f"{base}/payments/{payment.id}/failure?intent={{PAYMENT_INTENT_ID}}&{qs}",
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


# ── Tournament refund (paid, but not playing) ──────────────────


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
            if settings.is_development
            else "Refund processing error"
        )
        raise HTTPException(status_code=500, detail=detail)


async def _tournament_refund_impl(
    body: TournamentRefundBody,
    current_user: User,
    db: AsyncSession,
) -> dict:
    """Give the caller's tournament payment back to their wallet.

    Leaving / being removed from a tournament refunds automatically on the
    server, so this endpoint only matters for a player who paid and is not
    playing. It refuses once the tournament has started (or finished) and the
    caller holds a seat in it — otherwise anyone could play and then take
    the money back.
    """
    user_id = current_user.id

    # Lock the tournament row: start/leave/kick take the same lock, so the
    # status and roster read below cannot change under us.
    t_status = (await db.execute(
        text("SELECT status::text FROM tournaments WHERE id = :tid FOR UPDATE"),
        {"tid": body.tournament_id},
    )).scalar_one_or_none()
    if t_status is None:
        raise HTTPException(status_code=404, detail="Tournament not found")

    participant_status = (await db.execute(
        text(
            "SELECT status FROM tournament_participants "
            "WHERE tournament_id = :tid AND user_id = :uid"
        ),
        {"tid": body.tournament_id, "uid": user_id},
    )).scalar_one_or_none()

    holds_seat = participant_status in ("confirmed", "invited")
    if t_status in ("active", "completed") and holds_seat:
        raise HTTPException(
            status_code=400,
            detail="Турнир уже начался — возврат оплаты недоступен",
        )

    credited = await refund_participant_to_wallet(
        db,
        tournament_id=body.tournament_id,
        user_id=user_id,
        description=f"Возврат оплаты за турнир #{body.tournament_id}",
    )
    if not credited:
        return {"status": "no_payment", "credited": 0}

    return {
        "status": "refunded_to_wallet",
        "credited": credited,
        "currency": settings.default_currency,
    }


# ── Test checkout ──────────────────────────────────────────────


class TestCheckoutBody(BaseModel):
    tournament_code: str = ""


@router.post("/test-checkout")
async def test_checkout(
    body: TestCheckoutBody,
    _: User = Depends(require_admin),
) -> dict:
    """Direct Ziina test intent. Admin only, and only when ziina_test_mode=True."""
    if not settings.ziina_test_mode:
        raise HTTPException(status_code=403, detail="Test checkout only available in test mode")

    base = settings.frontend_url.rstrip("/")
    code = body.tournament_code if body.tournament_code.isalnum() else ""
    qs_extra = f"&tournament={code}" if code else ""

    try:
        result = await ziina_client.create_payment_intent(
            amount=500,
            currency="AED",
            message="PadelBook test payment (5 AED)",
            success_url=f"{base}/payments/test/success?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
            cancel_url=f"{base}/payments/test/cancel?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
            failure_url=f"{base}/payments/test/failure?intent={{PAYMENT_INTENT_ID}}{qs_extra}",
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
