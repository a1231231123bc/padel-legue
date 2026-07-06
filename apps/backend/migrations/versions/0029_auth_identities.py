"""Auth groundwork: identities + device tokens; telegram_id becomes optional.

Prepares the move off Telegram-only identity:
* ``auth_identities`` — linked login methods (dev/telegram/apple/google/vk).
* ``device_tokens`` — push targets (web-push/APNs/FCM).
* ``users.telegram_id`` made nullable so OAuth-only users can exist.
* Existing users backfilled with a ``telegram`` identity.

Non-destructive. Real OAuth providers are wired later (code only).

Revision ID: 0029
Revises: 0028
Create Date: 2026-07-05
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_identities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_uid", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("provider", "provider_uid", name="uq_provider_identity"),
    )
    op.create_index("ix_auth_identities_user_id", "auth_identities", ["user_id"])

    op.create_table(
        "device_tokens",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(16), nullable=False),
        sa.Column("push_provider", sa.String(16), nullable=False, server_default=sa.text("'webpush'")),
        sa.Column("token", sa.String(512), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token", name="uq_device_token"),
    )
    op.create_index("ix_device_tokens_user_id", "device_tokens", ["user_id"])

    # Telegram is now just one identity — allow users without one.
    op.alter_column("users", "telegram_id", existing_type=sa.BigInteger(), nullable=True)

    # Backfill a telegram identity for every existing user.
    op.execute(
        """
        INSERT INTO auth_identities (user_id, provider, provider_uid)
        SELECT id, 'telegram', telegram_id::text
        FROM users
        WHERE telegram_id IS NOT NULL
        ON CONFLICT (provider, provider_uid) DO NOTHING
        """
    )


def downgrade() -> None:
    op.alter_column("users", "telegram_id", existing_type=sa.BigInteger(), nullable=False)
    op.drop_index("ix_device_tokens_user_id", table_name="device_tokens")
    op.drop_table("device_tokens")
    op.drop_index("ix_auth_identities_user_id", table_name="auth_identities")
    op.drop_table("auth_identities")
