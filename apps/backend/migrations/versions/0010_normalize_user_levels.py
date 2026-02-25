"""normalize user levels to D-/D/D+/C-/C/C+

Revision ID: 0010
Revises: 0009
Create Date: 2026-02-25
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE users
        SET level = CASE level
            WHEN '-D' THEN 'D-'
            WHEN '-C' THEN 'D'
            WHEN '-B' THEN 'D+'
            WHEN '-A' THEN 'C-'
            WHEN 'D' THEN 'D'
            WHEN 'C' THEN 'C'
            WHEN 'B' THEN 'C+'
            WHEN 'D-' THEN 'D-'
            WHEN 'D+' THEN 'D+'
            WHEN 'C-' THEN 'C-'
            WHEN 'C+' THEN 'C+'
            ELSE 'C'
        END
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE users
        SET level = CASE level
            WHEN 'D-' THEN '-D'
            WHEN 'D' THEN 'D'
            WHEN 'D+' THEN '-B'
            WHEN 'C-' THEN '-A'
            WHEN 'C' THEN 'C'
            WHEN 'C+' THEN 'B'
            ELSE 'C'
        END
        """
    )
