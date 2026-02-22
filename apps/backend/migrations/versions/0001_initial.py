"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-02-21
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- users ---
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.String(64), nullable=True),
        sa.Column("first_name", sa.String(128), nullable=False),
        sa.Column("last_name", sa.String(128), nullable=True),
        sa.Column("photo_url", sa.String(512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("games_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wins_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rating", sa.Float(), nullable=False, server_default="5.0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_users_telegram_id", "users", ["telegram_id"], unique=True)

    # --- courts ---
    op.create_table(
        "courts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("court_type", sa.String(32), nullable=False, server_default="indoor"),
        sa.Column("surface", sa.String(64), nullable=False, server_default="artificial_grass"),
        sa.Column("price_per_hour", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="AED"),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("rating", sa.Float(), nullable=False, server_default="5.0"),
        sa.Column("reviews_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "amenities",
            postgresql.ARRAY(sa.String()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("image_url", sa.String(512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("open_time", sa.String(5), nullable=False, server_default="08:00"),
        sa.Column("close_time", sa.String(5), nullable=False, server_default="22:00"),
        sa.Column("slot_duration", sa.Integer(), nullable=False, server_default="60"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # --- bookings ---
    # Create enum type explicitly so it's idempotent
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE bookingstatus AS ENUM ('pending', 'confirmed', 'cancelled', 'completed'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$"
    )

    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(16), nullable=False),
        sa.Column("court_id", sa.Integer(), sa.ForeignKey("courts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("organizer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("duration_hours", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("total_price", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="AED"),
        sa.Column("payment_method", sa.String(32), nullable=True),
        sa.Column("payment_id", sa.String(128), nullable=True),
        sa.Column("reminder_sent", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("court_id", "date", "start_time", name="uq_court_slot"),
    )
    # Cast status column to enum type (must drop default first)
    op.execute("ALTER TABLE bookings ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE bookings ALTER COLUMN status TYPE bookingstatus "
        "USING status::bookingstatus"
    )
    op.execute("ALTER TABLE bookings ALTER COLUMN status SET DEFAULT 'pending'")
    op.create_index("ix_bookings_code", "bookings", ["code"], unique=True)
    op.create_index("ix_bookings_court_id", "bookings", ["court_id"])
    op.create_index("ix_bookings_organizer_id", "bookings", ["organizer_id"])

    # --- booking_players ---
    op.create_table(
        "booking_players",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("booking_id", sa.Integer(), sa.ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_confirmed", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("booking_id", "user_id", name="uq_booking_player"),
    )
    op.create_index("ix_booking_players_booking_id", "booking_players", ["booking_id"])
    op.create_index("ix_booking_players_user_id", "booking_players", ["user_id"])


def downgrade() -> None:
    op.drop_table("booking_players")
    op.drop_table("bookings")
    op.execute("DROP TYPE IF EXISTS bookingstatus")
    op.drop_table("courts")
    op.drop_table("users")
