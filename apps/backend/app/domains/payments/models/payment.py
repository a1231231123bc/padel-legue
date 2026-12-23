"""Payment row — one per Ziina Payment Intent (or wallet-only transaction).

Migrated from the standalone ``apps/payments`` service into the backend
modular monolith on 2026-05.
"""

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PaymentStatus(str, enum.Enum):
    created = "created"
    requires_payment = "requires_payment"
    requires_action = "requires_action"
    pending = "pending"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    refunded = "refunded"


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    booking_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    tournament_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    ziina_intent_id: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )

    # Which of the club's Ziina accounts got the money (settings.ziina_accounts).
    ziina_account: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    wallet_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wallet_debited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="AED")

    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="paymentstatus", create_type=True),
        nullable=False,
        default=PaymentStatus.created,
    )

    redirect_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    ziina_raw_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    fee_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    tip_amount: Mapped[float | None] = mapped_column(Float, nullable=True)

    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<Payment id={self.id} booking={self.booking_id} "
            f"ziina={self.ziina_intent_id} status={self.status}>"
        )
