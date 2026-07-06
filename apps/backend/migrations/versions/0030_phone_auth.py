"""Phone/SMS login: users.phone + users.city, and the phone_otps code store.

Adds the phone identity for Padel League's phone-number login:
* ``users.phone`` — unique, nullable (legacy Telegram users keep NULL).
* ``users.city`` — collected in the onboarding profile step.
* ``phone_otps`` — short-lived, hashed one-time codes.

Non-destructive. The ``phone`` auth provider is code-only (no enum in DB).

Revision ID: 0030
Revises: 0029
Create Date: 2026-07-06
"""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("city", sa.String(128), nullable=True))
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)

    op.create_table(
        "phone_otps",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phone", sa.String(20), nullable=False),
        sa.Column("code_hash", sa.String(128), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_phone_otps_phone", "phone_otps", ["phone"])


def downgrade() -> None:
    op.drop_index("ix_phone_otps_phone", table_name="phone_otps")
    op.drop_table("phone_otps")
    op.drop_index("ix_users_phone", table_name="users")
    op.drop_column("users", "city")
    op.drop_column("users", "phone")
