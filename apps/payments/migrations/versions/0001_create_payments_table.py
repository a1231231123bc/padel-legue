"""create payments table

Revision ID: pay_0001
Revises:
Create Date: 2026-02-27
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "pay_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DO $$ BEGIN "
               "CREATE TYPE paymentstatus AS ENUM ("
               "'created','requires_payment','requires_action',"
               "'pending','completed','failed','cancelled','refunded'); "
               "EXCEPTION WHEN duplicate_object THEN NULL; END $$")

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("ziina_intent_id", sa.String(128), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="AED"),
        sa.Column(
            "status",
            postgresql.ENUM(
                "created", "requires_payment", "requires_action",
                "pending", "completed", "failed", "cancelled", "refunded",
                name="paymentstatus", create_type=False,
            ),
            nullable=False,
            server_default="created",
        ),
        sa.Column("redirect_url", sa.Text(), nullable=True),
        sa.Column("ziina_raw_status", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("fee_amount", sa.Float(), nullable=True),
        sa.Column("tip_amount", sa.Float(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("ziina_intent_id"),
    )

    op.create_index("ix_payments_booking_id", "payments", ["booking_id"])
    op.create_index("ix_payments_ziina_intent_id", "payments", ["ziina_intent_id"])


def downgrade() -> None:
    op.drop_index("ix_payments_ziina_intent_id")
    op.drop_index("ix_payments_booking_id")
    op.drop_table("payments")
    op.execute("DROP TYPE paymentstatus")
