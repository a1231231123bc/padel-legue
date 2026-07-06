"""User wallet identity + append-only transaction log.

Append-only ledger semantics (since 2026-05, migration 0023):

* Balance is **derived** from ``SUM(wallet_transactions.amount)``.
* The ``UserWallet`` row exists to anchor identity (one row per user,
  with currency) and to act as a lock target — credit/debit acquire
  ``with_for_update`` on this row to serialize concurrent ledger writes
  for the same user.
* The previous mutable ``balance`` column has been dropped. Read
  ``balance_after`` on the latest transaction for a cached snapshot.

Use ``app.domains.payments.services.wallet`` helpers; do not insert
``WalletTransaction`` rows directly outside that module.
"""

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TransactionType(str, enum.Enum):
    cancellation_credit = "cancellation_credit"
    booking_debit = "booking_debit"
    tournament_debit = "tournament_debit"
    tournament_refund_credit = "tournament_refund_credit"
    manual_credit = "manual_credit"
    manual_debit = "manual_debit"


class UserWallet(Base):
    __tablename__ = "user_wallets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="RUB")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"<UserWallet user={self.user_id} {self.currency}>"


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[TransactionType] = mapped_column(
        Enum(TransactionType, name="transactiontype", create_type=True), nullable=False
    )

    reference_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<WalletTransaction id={self.id} user={self.user_id} "
            f"amount={self.amount} type={self.type}>"
        )
