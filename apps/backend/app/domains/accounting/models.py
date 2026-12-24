"""Accounting tables.

Amounts are integers in fils (1 AED = 100), like in the payments domain.
User and tournament ids carry no foreign keys on purpose (also like
``payments``): deleting a player or a tournament must not erase money history,
so names are copied into the entry.
"""

import enum
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Index, Integer, String, false, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class EntryKind(str, enum.Enum):
    fee = "fee"  # a player's entry fee
    income = "income"  # sponsor and other income
    expense = "expense"
    # A player's own money kept by the club: moves the cash box, not the profit.
    deposit = "deposit"  # cash put on a player's balance
    payout = "payout"  # cash given back from the balance


class AccountingEntry(Base):
    __tablename__ = "accounting_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    # NULL = not tied to a tournament (e.g. a box of balls for the season).
    tournament_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(16), nullable=False, default="other")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    player_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # False = an expense still to be paid / income not received yet: it counts
    # in the profit but not in the common cash box.
    is_paid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # A fee taken from the player's balance: that cash came in as a deposit.
    from_balance: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # The money came to this Ziina account, not to the cash box.
    ziina_account: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The money was taken at the reception, not by the organizers: not in the cash box either.
    at_reception: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # The admin who took the cash; NULL = not written down. No foreign key, see above.
    cash_holder_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A fee of 0 covered by one of the free games of this grant.
    free_grant_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Makes a repeated tap on "save" or "top up" harmless.
    request_id: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    has_receipt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Entries are never erased, so a mistake can be traced.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        # Not unique: a player may bring the fee in parts.
        Index(
            "ix_accounting_fee",
            "tournament_id",
            "player_id",
            postgresql_where=text("kind = 'fee' AND deleted_at IS NULL"),
        ),
    )


class AccountingChange(Base):
    """What was corrected in the books after it had been written down, and by whom.

    Rows are only added.
    """

    __tablename__ = "accounting_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(16), nullable=False)  # edit, pay, delete, merge
    entry_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # NULL for a merge
    before: Mapped[dict] = mapped_column(JSON, nullable=False)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # NULL: deleted
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AccountingBook(Base):
    """Per-tournament state: the plan and whether it is closed."""

    __tablename__ = "accounting_books"

    tournament_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    plan_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class LateLeave(Base):
    """A player who gave up a place after the refund deadline.

    The participant row is gone by then, but by the club rules the fee is still
    due, and a fee already paid is not returned.
    """

    __tablename__ = "late_leaves"

    tournament_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    left_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FreeGameGrant(Base):
    """Free games an admin gave to a player. How many are used is counted by the fees."""

    __tablename__ = "free_game_grants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    games: Mapped[int] = mapped_column(Integer, nullable=False)
    # The last day of a game they can be used for; NULL = no term.
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    granted_by_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # Makes a repeated tap harmless.
    request_id: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Taken back: the unused games are gone, those already used stay used.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class WebSession(Base):
    """Browser login confirmed in the Telegram bot.

    The browser keeps a random secret in an HttpOnly cookie; the bot link
    carries a different random token. Only hashes are stored.
    """

    __tablename__ = "web_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    browser_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    link_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(2), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
