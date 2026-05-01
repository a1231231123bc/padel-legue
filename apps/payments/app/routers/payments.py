import hashlib
import hmac
import logging
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_telegram_user
from app.config import settings
from app.database import get_db
from app.models.payment import Payment, PaymentStatus
from app.models.wallet import TransactionType
from app.schemas.payment import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    PaymentStatusResponse,
    RefundRequest,
    RefundResponse,
)
from app.services.ziina import ZiinaError, ziina_client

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
        if settings.environment == "production":
            logger.error("ZIINA_WEBHOOK_SECRET not set in production — rejecting webhook")
            return False
        logger.warning("ZIINA_WEBHOOK_SECRET not set — skipping HMAC verification (dev only)")
        return True
    expected = hmac.new(
        settings.ziina_webhook_secret.encode(),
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


# ── Create payment ─────────────────────────────────────────────

@router.post("/create", response_model=CreatePaymentResponse)
async def create_payment(
    body: CreatePaymentRequest,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> CreatePaymentResponse:
    """
    Initiate payment for a booking.
    1. If user has enough wallet balance → pay instantly, no Ziina redirect.
    2. Otherwise → create Ziina Payment Intent and return redirect URL.
    """
    from sqlalchemy import text

    row = (await db.execute(
        text(
            "SELECT id, total_price, currency, status, organizer_id "
            "FROM bookings WHERE id = :bid"
        ),
        {"bid": body.booking_id},
    )).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail="Booking not found")

    if row["status"] not in ("pending",):
        raise HTTPException(status_code=400, detail=f"Booking status is '{row['status']}', expected 'pending'")

    user_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()

    if not user_row or user_row["id"] != row["organizer_id"]:
        raise HTTPException(status_code=403, detail="Only the booking organizer can pay")

    # Check for existing non-terminal payment for this booking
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
    user_id = user_row["id"]

    # ── Try wallet payment first ───────────────────────────────
    from app.routers.wallet import debit_wallet, get_or_create_wallet
    wallet = await get_or_create_wallet(db, user_id)

    if wallet.balance >= amount_fils:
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

    # ── Not enough balance → Ziina payment ─────────────────────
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


# ── Webhook from Ziina ─────────────────────────────────────────

@router.post("/webhook")
async def ziina_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Receive payment status updates from Ziina.
    Verifies HMAC signature, updates payment + booking status.
    """
    body = await request.body()
    signature = request.headers.get("X-Hmac-Signature", "")

    if not _verify_webhook_signature(body, signature):
        logger.warning("Webhook HMAC verification failed")
        raise HTTPException(status_code=401, detail="Invalid signature")

    # IP allowlist for Ziina webhooks in production
    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "")
    if client_ip and settings.environment == "production":
        real_ip = client_ip.split(",")[0].strip()
        if real_ip not in ZIINA_WEBHOOK_IPS:
            logger.warning("Webhook BLOCKED from unknown IP: %s", real_ip)
            raise HTTPException(status_code=403, detail="Forbidden")

    payload = await request.json()
    event = payload.get("event", "")
    data = payload.get("data", {})

    logger.info("Webhook received: event=%s intent=%s status=%s", event, data.get("id"), data.get("status"))

    if event != "payment_intent.status.updated":
        return {"status": "ignored", "event": event}

    intent_id = data.get("id")
    if not intent_id:
        raise HTTPException(status_code=400, detail="Missing payment intent id")

    payment = (await db.execute(
        select(Payment).where(Payment.ziina_intent_id == intent_id)
    )).scalar_one_or_none()

    if not payment:
        logger.warning("Webhook for unknown intent: %s", intent_id)
        raise HTTPException(status_code=404, detail="Payment not found")

    # Idempotency: don't reprocess terminal states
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
        payment.error_message = data["latest_error"].get("message")

    if new_status == PaymentStatus.completed:
        payment.paid_at = datetime.now(UTC)
        # Update booking in shared DB
        from sqlalchemy import text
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

        # Debit wallet portion for tournament partial payments (only on success)
        if payment.tournament_id is not None and payment.wallet_amount > 0:
            from app.routers.wallet import debit_wallet
            now = datetime.now(UTC)
            await debit_wallet(
                db,
                payment.user_id,
                payment.wallet_amount,
                TransactionType.tournament_debit,
                reference_type="tournament",
                reference_id=payment.tournament_id,
                description=f"Partial payment for tournament #{payment.tournament_id}",
            )
            payment.wallet_debited_at = now
            logger.info(
                "Debited %s fils from wallet for completed tournament payment %s",
                payment.wallet_amount, payment.id,
            )

        # Edit tournament pay-or-decline DM to paid state (single "Посмотреть детали" button)
        if payment.tournament_id is not None and settings.bot_secret and settings.backend_url:
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.post(
                        f"{settings.backend_url.rstrip('/')}/api/v1/internal/edit-tournament-pay-dm",
                        json={"user_id": payment.user_id, "tournament_id": payment.tournament_id},
                        headers={"X-Bot-Secret": settings.bot_secret},
                    )
                    if r.status_code >= 400:
                        logger.warning(
                            "edit-tournament-pay-dm failed: %s %s", r.status_code, r.text
                        )
                    else:
                        logger.info(
                            "Edited pay DM to paid for user %s tournament %s",
                            payment.user_id, payment.tournament_id,
                        )
            except Exception as e:
                logger.warning("edit-tournament-pay-dm request failed: %s", e, exc_info=True)

    elif new_status == PaymentStatus.failed:
        payment.error_message = data.get("latest_error", {}).get("message", "Payment failed")
        # Refund wallet portion only if we had debited it (old flow or edge case)
        if (
            payment.tournament_id is not None
            and payment.wallet_amount > 0
            and payment.wallet_debited_at is not None
        ):
            from app.routers.wallet import credit_wallet
            await credit_wallet(
                db,
                payment.user_id,
                payment.wallet_amount,
                TransactionType.tournament_refund_credit,
                reference_type="tournament",
                reference_id=payment.tournament_id,
                description="Card payment failed, wallet portion refunded",
            )
            logger.info(
                "Refunded %s fils to wallet for failed tournament payment %s",
                payment.wallet_amount, payment.id,
            )

    elif new_status == PaymentStatus.cancelled:
        from sqlalchemy import text
        await db.execute(
            text(
                "UPDATE bookings SET status = 'cancelled', updated_at = NOW() "
                "WHERE id = :bid AND status = 'pending'"
            ),
            {"bid": payment.booking_id},
        )
        # Refund wallet portion only if we had debited it (old flow or edge case)
        if (
            payment.tournament_id is not None
            and payment.wallet_amount > 0
            and payment.wallet_debited_at is not None
        ):
            from app.routers.wallet import credit_wallet
            await credit_wallet(
                db,
                payment.user_id,
                payment.wallet_amount,
                TransactionType.tournament_refund_credit,
                reference_type="tournament",
                reference_id=payment.tournament_id,
                description="Card payment cancelled, wallet portion refunded",
            )
            logger.info(
                "Refunded %s fils to wallet for cancelled tournament payment %s",
                payment.wallet_amount, payment.id,
            )

    return {"status": "processed", "payment_status": new_status.value}


# ── Check payment status ────────────────────────────────────────

@router.get("/{payment_id}/status", response_model=PaymentStatusResponse)
async def get_payment_status(
    payment_id: int,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> PaymentStatusResponse:
    """Poll payment status (fallback if webhook is delayed)."""
    payment = (await db.execute(
        select(Payment).where(Payment.id == payment_id)
    )).scalar_one_or_none()

    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    # Ownership check: only the payer can poll status
    from sqlalchemy import text as _text
    caller_row = (await db.execute(
        _text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()
    if payment.user_id and caller_row and caller_row["id"] != payment.user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # If still in non-terminal state, poll Ziina for latest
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
                    payment.paid_at = datetime.now(UTC)
                    from sqlalchemy import text
                    await db.execute(
                        text(
                            "UPDATE bookings SET status = 'confirmed', "
                            "payment_method = 'ziina', payment_id = :intent_id, "
                            "updated_at = NOW() "
                            "WHERE id = :bid AND status = 'pending'"
                        ),
                        {"intent_id": payment.ziina_intent_id, "bid": payment.booking_id},
                    )
                    # Debit wallet for tournament partial (same as webhook)
                    if (
                        payment.tournament_id is not None
                        and payment.wallet_amount > 0
                        and payment.wallet_debited_at is None
                    ):
                        from app.routers.wallet import debit_wallet
                        now = datetime.now(UTC)
                        await debit_wallet(
                            db,
                            payment.user_id,
                            payment.wallet_amount,
                            TransactionType.tournament_debit,
                            reference_type="tournament",
                            reference_id=payment.tournament_id,
                            description=f"Partial payment for tournament #{payment.tournament_id}",
                        )
                        payment.wallet_debited_at = now
                await db.flush()
        except ZiinaError:
            pass  # return last known state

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


# ── Cancel booking → credit wallet ──────────────────────────────

@router.post("/cancel")
async def cancel_and_credit_wallet(
    body: RefundRequest,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Cancel a paid booking. Instead of refunding to the card via Ziina,
    the payment amount is credited to the user's wallet balance for future use.
    Only the booking organizer can cancel.
    """
    payment = (await db.execute(
        select(Payment).where(Payment.id == body.payment_id).with_for_update()
    )).scalar_one_or_none()

    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    if payment.status != PaymentStatus.completed:
        raise HTTPException(status_code=400, detail=f"Cannot cancel payment in status '{payment.status.value}'")

    from sqlalchemy import text

    # Find the booking organizer
    booking_row = (await db.execute(
        text("SELECT organizer_id FROM bookings WHERE id = :bid"),
        {"bid": payment.booking_id},
    )).mappings().first()

    if not booking_row:
        raise HTTPException(status_code=404, detail="Booking not found")

    # Only the booking organizer can cancel
    caller_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()
    if not caller_row or caller_row["id"] != booking_row["organizer_id"]:
        raise HTTPException(status_code=403, detail="Only the booking organizer can cancel")

    credit_amount = min(body.amount, payment.amount) if body.amount else payment.amount
    if credit_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid credit amount")

    # Credit wallet
    from app.routers.wallet import credit_wallet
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


# ── Refund to card (admin-only, exceptional cases) ──────────────

@router.post("/refund", response_model=RefundResponse)
async def refund_to_card(
    body: RefundRequest,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> RefundResponse:
    """
    Refund to the original payment method (Ziina/card).
    Admin-only. Normal cancellations go through /cancel.
    """
    from sqlalchemy import text

    # Admin check: caller must have admin/superadmin role
    caller_row = (await db.execute(
        text("SELECT role FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()
    if not caller_row or caller_row["role"] not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Admin access required")

    payment = (await db.execute(
        select(Payment).where(Payment.id == body.payment_id).with_for_update()
    )).scalar_one_or_none()

    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    if payment.status != PaymentStatus.completed:
        raise HTTPException(status_code=400, detail=f"Cannot refund payment in status '{payment.status.value}'")

    if payment.ziina_intent_id.startswith("wallet-"):
        raise HTTPException(status_code=400, detail="Wallet payments cannot be refunded to card. Use /cancel instead.")

    refund_amount = min(body.amount, payment.amount) if body.amount else payment.amount
    if refund_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid refund amount")

    try:
        result = await ziina_client.create_refund(payment.ziina_intent_id, refund_amount)
    except ZiinaError as e:
        raise HTTPException(status_code=502, detail=f"Refund failed: {e}")

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)

    from sqlalchemy import text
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


# ── Tournament checkout ───────────────────────────────────────


class TournamentCheckoutBody(BaseModel):
    tournament_id: int
    amount: int
    currency: str = "AED"
    tournament_code: str = ""


@router.post("/tournament-checkout")
async def tournament_checkout(
    body: TournamentCheckoutBody,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Create payment for tournament participation.
    Saves a Payment record so we can refund to wallet if user leaves.
    """
    try:
        return await _tournament_checkout_impl(body, tg_user, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("tournament-checkout crashed")
        detail = f"{type(e).__name__}: {e}" if settings.environment == "development" else "Payment processing error"
        raise HTTPException(status_code=500, detail=detail)


async def _tournament_checkout_impl(
    body: TournamentCheckoutBody,
    tg_user: dict,
    db: AsyncSession,
) -> dict:
    from sqlalchemy import text

    user_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    user_id = user_row["id"]

    # Validate amount against tournament price
    t_row = (await db.execute(
        text("SELECT format_settings FROM tournaments WHERE id = :tid"),
        {"tid": body.tournament_id},
    )).mappings().first()
    if not t_row:
        raise HTTPException(status_code=404, detail="Tournament not found")

    fs = t_row["format_settings"] or {}
    expected_price_aed = fs.get("participation_price_aed")
    if expected_price_aed is not None:
        expected_fils = int(expected_price_aed) * 100
        if body.amount != expected_fils:
            raise HTTPException(
                status_code=400,
                detail=f"Amount mismatch: expected {expected_fils} fils, got {body.amount}",
            )

    amount_fils = body.amount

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
        )
    )).scalars().all()

    for existing in existing_rows:
        if existing.status == PaymentStatus.completed:
            return {
                "status": "already_paid",
                "payment_id": existing.id,
                "redirect_url": "",
            }

        # For non-completed payments with a Ziina intent, check if Ziina
        # actually completed it (webhook may have been missed).
        if existing.redirect_url and not existing.ziina_intent_id.startswith("pending-"):
            ziina_status = None
            try:
                ziina_status = await ziina_client.get_payment_intent(existing.ziina_intent_id)
                mapped = ZIINA_STATUS_MAP.get(ziina_status.get("status", ""))
                if mapped == PaymentStatus.completed:
                    existing.status = PaymentStatus.completed
                    existing.paid_at = datetime.now(UTC)
                    existing.ziina_raw_status = ziina_status.get("status")
                    await db.flush()
                    logger.info("Payment %s was completed on Ziina (missed webhook)", existing.id)
                    return {
                        "status": "already_paid",
                        "payment_id": existing.id,
                        "redirect_url": "",
                    }
                if mapped in (PaymentStatus.failed, PaymentStatus.cancelled):
                    existing.status = mapped
                    await db.flush()
                    # fall through to create new payment
                    continue
            except ZiinaError:
                pass
            # Re-check: wallet balance may have changed — recalc card amount before reusing
            from app.routers.wallet import get_or_create_wallet
            wallet = await get_or_create_wallet(db, user_id)
            wallet_apply = min(wallet.balance, amount_fils) if wallet.balance > 0 else 0
            card_amount = amount_fils - wallet_apply
            ziina_amount = ziina_status.get("amount") if ziina_status else None
            if ziina_amount is not None and ziina_amount != card_amount:
                existing.status = PaymentStatus.cancelled
                await db.flush()
                logger.info(
                    "Existing intent amount %s != current card_amount %s, cancelling old payment %s (user %s)",
                    ziina_amount, card_amount, existing.id, user_id,
                )
                continue
            return {
                "status": "ok",
                "payment_id": existing.id,
                "redirect_url": existing.redirect_url,
            }

        if existing.ziina_intent_id.startswith("pending-"):
            existing.status = PaymentStatus.cancelled
            await db.flush()

    from app.routers.wallet import debit_wallet, get_or_create_wallet
    wallet = await get_or_create_wallet(db, user_id)

    wallet_apply = min(wallet.balance, amount_fils) if wallet.balance > 0 else 0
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
            currency=body.currency,
            status=PaymentStatus.completed,
            paid_at=datetime.now(UTC),
        )
        db.add(payment)
        await db.flush()

        logger.info("Tournament %s paid from wallet (user %s)", body.tournament_id, user_id)
        return {
            "status": "paid_from_wallet",
            "payment_id": payment.id,
            "redirect_url": "",
        }

    logger.info(
        "Tournament %s partial: wallet_apply=%s fils, card_amount=%s fils → Ziina (user %s)",
        body.tournament_id, wallet_apply, card_amount, user_id,
    )

    temp_intent_id = f"pending-{uuid4()}"
    payment = Payment(
        tournament_id=body.tournament_id,
        user_id=user_id,
        ziina_intent_id=temp_intent_id,
        amount=amount_fils,
        wallet_amount=wallet_apply,
        currency=body.currency,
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
        intent = await ziina_client.create_payment_intent(
            amount=card_amount,
            currency=body.currency,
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


# ── Tournament refund to wallet ──────────────────────────────


class TournamentRefundBody(BaseModel):
    tournament_id: int


@router.post("/tournament-refund")
async def tournament_refund_to_wallet(
    body: TournamentRefundBody,
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    When user leaves a paid tournament, credit the payment amount to their wallet.
    """
    try:
        return await _tournament_refund_impl(body, tg_user, db)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("tournament-refund crashed")
        detail = f"{type(e).__name__}: {e}" if settings.environment == "development" else "Refund processing error"
        raise HTTPException(status_code=500, detail=detail)


async def _tournament_refund_impl(
    body: TournamentRefundBody,
    tg_user: dict,
    db: AsyncSession,
) -> dict:
    from sqlalchemy import text

    user_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    user_id = user_row["id"]

    payment = (await db.execute(
        select(Payment).where(
            Payment.tournament_id == body.tournament_id,
            Payment.user_id == user_id,
            Payment.status == PaymentStatus.completed,
        ).with_for_update()
    )).scalar_one_or_none()

    if not payment:
        return {"status": "no_payment", "credited": 0}

    from app.routers.wallet import credit_wallet
    await credit_wallet(
        db, user_id, payment.amount,
        tx_type=TransactionType.tournament_refund_credit,
        reference_type="tournament",
        reference_id=body.tournament_id,
        description=f"Refund for leaving tournament #{body.tournament_id}",
    )

    payment.status = PaymentStatus.refunded
    payment.refunded_at = datetime.now(UTC)
    await db.flush()

    logger.info(
        "Tournament %s: user %s left, %s fils credited to wallet",
        body.tournament_id, user_id, payment.amount,
    )

    return {
        "status": "refunded_to_wallet",
        "credited": payment.amount,
        "currency": payment.currency,
    }


# ── Test checkout (only in test mode) ────────────────────────

class TestCheckoutBody(BaseModel):
    tournament_code: str = ""


@router.post("/test-checkout")
async def test_checkout(body: TestCheckoutBody) -> dict:
    """
    Create a test payment intent directly via Ziina (test mode only).
    No auth required. Returns redirect URL to Ziina hosted payment page.
    Use test card: 4242 4242 4242 4242, any future expiry, any CVV.
    """
    if not settings.ziina_test_mode:
        raise HTTPException(status_code=403, detail="Test checkout only available in test mode")

    base = settings.frontend_url.rstrip("/")
    qs_extra = f"&tournament={body.tournament_code}" if body.tournament_code else ""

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
