"""Receipts players send to the bot after paying by the club's Ziina link."""

import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ReceiptStatus(str, enum.Enum):
    which_game = "which_game"  # the player owes for several games and has to pick one
    review = "review"  # something does not add up: an admin decides
    accepted = "accepted"
    rejected = "rejected"


class PaymentReceipt(Base):
    """The picture itself stays in Telegram, here is only what was read on it."""

    __tablename__ = "payment_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tournament_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)

    file_id: Mapped[str] = mapped_column(String(255), nullable=False)
    # photo, document; none: the player only said they had paid
    file_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # The parsed text (receipt_text.Receipt) and, in Russian, what did not add up.
    found: Mapped[dict] = mapped_column(JSON, nullable=False)
    problems: Mapped[list] = mapped_column(JSON, nullable=False, default=list)

    payment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # NULL: the bot
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
