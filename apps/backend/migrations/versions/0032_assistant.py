"""AI assistants connected over MCP.

Revision ID: 0032_assistant
Revises: 0031_level_groups
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0032_assistant"
down_revision = "0031_level_groups"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "assistant_clients",
        sa.Column("client_id", sa.String(64), primary_key=True),
        sa.Column("info", sa.JSON, nullable=False),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "assistant_connections",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "client_id",
            sa.String(64),
            sa.ForeignKey("assistant_clients.client_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("last_used_at", TS, nullable=True),
    )
    op.create_index("ix_assistant_connections_user_id", "assistant_connections", ["user_id"])
    op.create_table(
        "assistant_tokens",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column(
            "connection_id",
            sa.Integer,
            sa.ForeignKey("assistant_connections.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("data", sa.JSON, nullable=True),
        sa.Column("expires_at", TS, nullable=False),
    )
    op.create_index("ix_assistant_tokens_connection_id", "assistant_tokens", ["connection_id"])


def downgrade() -> None:
    op.drop_table("assistant_tokens")
    op.drop_table("assistant_connections")
    op.drop_table("assistant_clients")
