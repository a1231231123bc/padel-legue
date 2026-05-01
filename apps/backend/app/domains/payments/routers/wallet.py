"""Wallet HTTP API. Mounted at /api/v1/wallet.

Balance is computed from the append-only ledger on every read.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.domains.payments.models.wallet import WalletTransaction
from app.domains.payments.schemas.wallet import (
    WalletResponse,
    WalletTransactionResponse,
    WalletTransactionsListResponse,
)
from app.domains.payments.services.wallet import (
    format_balance,
    get_balance,
    get_or_create_wallet,
)
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", response_model=WalletResponse)
async def get_wallet(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WalletResponse:
    wallet = await get_or_create_wallet(db, current_user.id)
    balance = await get_balance(db, current_user.id)
    return WalletResponse(
        user_id=wallet.user_id,
        balance=balance,
        balance_display=format_balance(balance, wallet.currency),
        currency=wallet.currency,
    )


@router.get("/transactions", response_model=WalletTransactionsListResponse)
async def get_transactions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WalletTransactionsListResponse:
    wallet = await get_or_create_wallet(db, current_user.id)
    balance = await get_balance(db, current_user.id)

    txs = (await db.execute(
        select(WalletTransaction)
        .where(WalletTransaction.user_id == current_user.id)
        .order_by(WalletTransaction.created_at.desc())
        .limit(50)
    )).scalars().all()

    return WalletTransactionsListResponse(
        transactions=[WalletTransactionResponse.model_validate(tx) for tx in txs],
        balance=balance,
        currency=wallet.currency,
    )
