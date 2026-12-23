"""One append-only table with everything that happens in the club's app.

Two kinds of rows get in:

* every change of data. They are written by the database itself (triggers, see
  migration 0047), in the same transaction as the change. So a change can't
  miss the journal, whether it came from the app, the bot, the scheduler or SQL
  typed on the server, and a change that was rolled back leaves no row;
* events that change no data: a refused request, a button pressed in the bot,
  a message the bot sent. They are written by ``record.py``.

The first rows are a snapshot of all tables on the day the journal began, so
the state of any row at any moment is its latest ``after`` up to that moment.

Nothing here is a foreign key: the journal must outlive what it describes.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

# Tables whose changes are journalled, with the columns left out: noise, pictures.
# The migration that adds a table here must also create its trigger.
TRACKED: dict[str, tuple[str, ...]] = {
    "users": ("updated_at", "photo_url"),
    "courts": (),
    "bookings": ("updated_at",),
    "booking_players": (),
    "tournaments": (),
    "tournament_participants": (),
    "tournament_matches": (),
    "rating_changes": (),
    "accounting_entries": (),
    "accounting_changes": (),
    "accounting_books": (),
    "late_leaves": (),
    "free_game_grants": (),
    "player_prices": (),
    "payments": ("updated_at",),
    "payment_receipts": (),
    "user_wallets": ("updated_at",),
    "wallet_transactions": (),
    "notifications": ("is_read",),
    "outbox": ("attempts", "scheduled_for"),
    "announcement_images": ("data",),
    "site_texts": ("updated_at",),
    "assistant_connections": ("last_used_at",),
}
# Login secrets and the journal itself.
NOT_TRACKED = {"web_sessions", "assistant_clients", "assistant_tokens", "journal"}


class JournalEvent(Base):
    __tablename__ = "journal"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), nullable=False
    )
    # app, bot, site, assistant, payment (Ziina's webhook), auto (the scheduler),
    # server (SQL typed by hand, a migration)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    # Ties together everything one tap has caused.
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # A table name, or: request, bot_in, bot_out, unpaid, export
    subject: Mapped[str] = mapped_column(String(32), nullable=False)
    # insert, update, delete, snapshot; for a request its HTTP status
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    row_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tournament_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # insert: only after; delete: only before; update: before holds the changed
    # columns alone and after the whole row.
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    __table_args__ = (
        Index("ix_journal_at", "at"),
        Index("ix_journal_subject_row", "subject", "row_id"),
    )
