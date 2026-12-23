"""Receipts players send to the bot after paying by a link.

Revision ID: 0043_payment_receipts
Revises: 0042_ziina_accounts
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0043_payment_receipts"
down_revision = "0042_ziina_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payment_receipts",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer, nullable=False),
        sa.Column("tournament_id", sa.Integer, nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("file_id", sa.String(255), nullable=False),
        sa.Column("file_kind", sa.String(16), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("found", sa.JSON, nullable=False),
        sa.Column("problems", sa.JSON, nullable=False),
        sa.Column("payment_id", sa.Integer, nullable=True),
        sa.Column("decided_by_id", sa.Integer, nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    for column in ("user_id", "tournament_id", "sha256"):
        op.create_index(f"ix_payment_receipts_{column}", "payment_receipts", [column])


def downgrade() -> None:
    op.drop_table("payment_receipts")
