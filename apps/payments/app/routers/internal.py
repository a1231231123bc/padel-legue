"""Internal API for backend-to-payments communication."""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.payment import Payment, PaymentStatus
from app.models.wallet import TransactionType
from app.services.wallet_reconcile import find_mismatches, summary as wallet_summary

logger = logging.getLogger(__name__)

router = APIRouter()


class RefundTournamentOnCancelBody(BaseModel):
    tournament_id: int


def _verify_bot_secret(x_bot_secret: str | None = Header(None, alias="X-Bot-Secret")) -> None:
    if not settings.bot_secret:
        raise HTTPException(status_code=503, detail="Internal API not configured")
    if x_bot_secret != settings.bot_secret:
        raise HTTPException(status_code=401, detail="Invalid secret")


@router.post("/refund-tournament-on-cancel")
async def refund_tournament_on_cancel(
    body: RefundTournamentOnCancelBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Called by backend when organizer cancels a tournament.
    Refunds all completed tournament payments to participants' wallets.
    """
    from app.routers.wallet import credit_wallet

    payments = (
        await db.execute(
            select(Payment).where(
                Payment.tournament_id == body.tournament_id,
                Payment.status == PaymentStatus.completed,
            ).with_for_update()
        )
    ).scalars().all()

    credited = 0
    for payment in payments:
        if not payment.user_id:
            continue
        try:
            await credit_wallet(
                db,
                payment.user_id,
                payment.amount,
                tx_type=TransactionType.tournament_refund_credit,
                reference_type="tournament",
                reference_id=body.tournament_id,
                description=f"Турнир отменён — возврат за турнир #{body.tournament_id}",
            )
            payment.status = PaymentStatus.refunded
            payment.refunded_at = datetime.now(UTC)
            credited += 1
            logger.info(
                "Tournament %s cancelled: refunded %s fils to user %s",
                body.tournament_id, payment.amount, payment.user_id,
            )
        except Exception as e:
            logger.exception(
                "Failed to refund user %s for tournament %s: %s",
                payment.user_id, body.tournament_id, e,
            )
            raise

    await db.flush()
    return {"status": "ok", "refunded_count": credited}


@router.get("/wallet-reconcile/summary")
async def wallet_reconcile_summary(
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Aggregate health snapshot of wallet integrity.

    Used as a preflight check before migrating to an append-only ledger.
    Anything other than ``mismatches: 0`` means a wallet's stored balance
    diverged from its transaction history.
    """
    return await wallet_summary(db)


@router.get("/wallet-reconcile/mismatches")
async def wallet_reconcile_mismatches(
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Detailed mismatch report. Use for forensic / one-off audits."""
    rows = await find_mismatches(db)
    return {
        "count": len(rows),
        "items": [
            {
                "user_id": m.user_id,
                "stored_balance": m.stored_balance,
                "computed_balance": m.computed_balance,
                "diff": m.diff,
            }
            for m in rows
        ],
    }
