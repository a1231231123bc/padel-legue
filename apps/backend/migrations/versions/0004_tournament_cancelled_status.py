"""add cancelled tournament status

Revision ID: 0004
Revises: 0003
Create Date: 2026-02-24
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_enum
                WHERE enumlabel = 'cancelled'
                  AND enumtypid = 'tournamentstatus'::regtype
            ) THEN
                ALTER TYPE tournamentstatus ADD VALUE 'cancelled';
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely in a simple migration.
    pass
