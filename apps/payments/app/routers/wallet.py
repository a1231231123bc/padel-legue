import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_telegram_user
from app.database import get_db
from app.models.wallet import TransactionType, UserWallet, WalletTransaction
from app.schemas.wallet import (
    WalletResponse,
    WalletTransactionResponse,
    WalletTransactionsListResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter()


async def get_or_create_wallet(
    db: AsyncSession, user_id: int, *, for_update: bool = False
) -> UserWallet:
    stmt = select(UserWallet).where(UserWallet.user_id == user_id)
    if for_update:
        stmt = stmt.with_for_update()
    wallet = (await db.execute(stmt)).scalar_one_or_none()

    if not wallet:
        wallet = UserWallet(user_id=user_id, balance=0)
        db.add(wallet)
        await db.flush()
        if for_update:
            stmt = (
                select(UserWallet)
                .where(UserWallet.id == wallet.id)
                .with_for_update()
            )
            wallet = (await db.execute(stmt)).scalar_one()

    return wallet


async def credit_wallet(
    db: AsyncSession,
    user_id: int,
    amount: int,
    tx_type: TransactionType,
    reference_type: str | None = None,
    reference_id: int | None = None,
    description: str | None = None,
) -> WalletTransaction:
    """Add funds to user's wallet and record the transaction."""
    wallet = await get_or_create_wallet(db, user_id, for_update=True)
    wallet.balance += amount
    new_balance = wallet.balance

    tx = WalletTransaction(
        user_id=user_id,
        amount=amount,
        type=tx_type,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        balance_after=new_balance,
    )
    db.add(tx)
    await db.flush()

    logger.info("Wallet credit: user=%s amount=%s type=%s balance=%s", user_id, amount, tx_type, new_balance)
    return tx


async def debit_wallet(
    db: AsyncSession,
    user_id: int,
    amount: int,
    tx_type: TransactionType,
    reference_type: str | None = None,
    reference_id: int | None = None,
    description: str | None = None,
) -> WalletTransaction:
    """Deduct funds from user's wallet and record the transaction."""
    wallet = await get_or_create_wallet(db, user_id, for_update=True)

    if wallet.balance < amount:
        raise ValueError(f"Insufficient balance: {wallet.balance} < {amount}")

    wallet.balance -= amount
    new_balance = wallet.balance

    tx = WalletTransaction(
        user_id=user_id,
        amount=-amount,
        type=tx_type,
        reference_type=reference_type,
        reference_id=reference_id,
        description=description,
        balance_after=new_balance,
    )
    db.add(tx)
    await db.flush()

    logger.info("Wallet debit: user=%s amount=%s type=%s balance=%s", user_id, amount, tx_type, new_balance)
    return tx


def _format_balance(amount_fils: int, currency: str) -> str:
    return f"{amount_fils / 100:.2f} {currency}"


# ── Endpoints ────────────────────────────────────────────────────

@router.get("", response_model=WalletResponse)
async def get_wallet(
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> WalletResponse:
    from sqlalchemy import text
    user_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    wallet = await get_or_create_wallet(db, user_row["id"])

    return WalletResponse(
        user_id=wallet.user_id,
        balance=wallet.balance,
        balance_display=_format_balance(wallet.balance, wallet.currency),
        currency=wallet.currency,
    )


@router.get("/transactions", response_model=WalletTransactionsListResponse)
async def get_transactions(
    tg_user: dict = Depends(get_telegram_user),
    db: AsyncSession = Depends(get_db),
) -> WalletTransactionsListResponse:
    from sqlalchemy import text
    user_row = (await db.execute(
        text("SELECT id FROM users WHERE telegram_id = :tg_id"),
        {"tg_id": tg_user["id"]},
    )).mappings().first()

    if not user_row:
        raise HTTPException(status_code=404, detail="User not found")

    wallet = await get_or_create_wallet(db, user_row["id"])

    txs = (await db.execute(
        select(WalletTransaction)
        .where(WalletTransaction.user_id == user_row["id"])
        .order_by(WalletTransaction.created_at.desc())
        .limit(50)
    )).scalars().all()

    return WalletTransactionsListResponse(
        transactions=[WalletTransactionResponse.model_validate(tx) for tx in txs],
        balance=wallet.balance,
        currency=wallet.currency,
    )



# /admin/reset endpoint removed — was unprotected and could wipe all wallets
