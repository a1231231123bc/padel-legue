"""Bring payments-domain tables into the backend alembic chain.

Up to 2026-05 these lived in a separate ``apps/payments`` service with
its own alembic chain (``pay_0001`` … ``pay_0007``). After merging the
service into the backend modular monolith we own one alembic chain.

Behaviour:
- If the tables already exist (from the old payments alembic), this
  migration only creates missing indexes — every CREATE uses
  ``if_not_exists`` so it's safe regardless of the prior chain state.
- On a fresh database it creates everything to the same shape that the
  combined pay_0001..pay_0007 chain produced.

After applying this once, the old ``apps/payments`` alembic state can be
forgotten — we no longer reference its revision IDs.

Revision ID: 0022
Revises: 0021
Create Date: 2026-05-01
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    bind = op.get_bind()
    return inspect(bind).has_table(name)


def upgrade() -> None:
    # ── payments table ──
    if not _has_table("payments"):
        op.create_table(
            "payments",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("booking_id", sa.Integer(), nullable=True),
            sa.Column("tournament_id", sa.Integer(), nullable=True),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("ziina_intent_id", sa.String(128), nullable=False, unique=True),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column(
                "wallet_amount", sa.Integer(), nullable=False, server_default=sa.text("0")
            ),
            sa.Column("wallet_debited_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "currency", sa.String(8), nullable=False, server_default=sa.text("'AED'")
            ),
            sa.Column(
                "status",
                sa.Enum(
                    "created",
                    "requires_payment",
                    "requires_action",
                    "pending",
                    "completed",
                    "failed",
                    "cancelled",
                    "refunded",
                    name="paymentstatus",
                ),
                nullable=False,
                server_default=sa.text("'created'"),
            ),
            sa.Column("redirect_url", sa.Text(), nullable=True),
            sa.Column("ziina_raw_status", sa.String(64), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("fee_amount", sa.Float(), nullable=True),
            sa.Column("tip_amount", sa.Float(), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    # ── user_wallets table ──
    if not _has_table("user_wallets"):
        op.create_table(
            "user_wallets",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), nullable=False, unique=True),
            sa.Column(
                "balance", sa.Integer(), nullable=False, server_default=sa.text("0")
            ),
            sa.Column(
                "currency", sa.String(8), nullable=False, server_default=sa.text("'AED'")
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    # ── wallet_transactions table ──
    if not _has_table("wallet_transactions"):
        op.create_table(
            "wallet_transactions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column(
                "type",
                sa.Enum(
                    "cancellation_credit",
                    "booking_debit",
                    "tournament_debit",
                    "tournament_refund_credit",
                    "manual_credit",
                    "manual_debit",
                    name="transactiontype",
                ),
                nullable=False,
            ),
            sa.Column("reference_type", sa.String(32), nullable=True),
            sa.Column("reference_id", sa.Integer(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("balance_after", sa.Integer(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    # ── Indexes (always create idempotently — pre-merge prod might be
    # at pay_0006 which is missing pay_0007's indexes) ──────────────
    op.create_index("ix_payments_booking_id", "payments", ["booking_id"], if_not_exists=True)
    op.create_index("ix_payments_tournament_id", "payments", ["tournament_id"], if_not_exists=True)
    op.create_index("ix_payments_user_id", "payments", ["user_id"], if_not_exists=True)
    op.create_index("ix_payments_ziina_intent_id", "payments", ["ziina_intent_id"], if_not_exists=True)
    op.create_index(
        "ix_payments_tournament_user_status",
        "payments",
        ["tournament_id", "user_id", "status"],
        if_not_exists=True,
    )

    op.create_index("ix_user_wallets_user_id", "user_wallets", ["user_id"], if_not_exists=True)

    op.create_index(
        "ix_wallet_transactions_user_id", "wallet_transactions", ["user_id"], if_not_exists=True
    )
    op.create_index(
        "ix_wallet_transactions_user_created",
        "wallet_transactions",
        ["user_id", "created_at"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_wallet_transactions_reference",
        "wallet_transactions",
        ["reference_type", "reference_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    # We don't drop these — wallets and payments are append-only data.
    # If a real downgrade is ever needed, do it manually with a backup
    # in hand.
    pass
