"""Rating ↔ level bands from the Bloom club table; rebuild all ratings.

New starting rating per self-assessed level (middle of its band):
D- 1.75 · D 2.25 · D+ 2.75 · C- 3.25 · C 3.75 · C+ 4.35.
Every player is reset to that value and all completed matches are replayed,
so ratings are as if the new table had been used from the start.

Downgrade restores the old starting table (D- 2.00 … C+ 3.25) and replays.

Revision ID: 0035_rating_level_bands
Revises: 0034_announcement_images
Create Date: 2026-12-22
"""

from alembic import op

revision = "0035_rating_level_bands"
down_revision = "0034_announcement_images"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.services.rating_rebuild import rebuild_all_ratings

    rebuild_all_ratings(op.get_bind())


def downgrade() -> None:
    from app.services.rating_rebuild import rebuild_all_ratings

    old = {"D-": 2.00, "D": 2.25, "D+": 2.50, "C-": 2.75, "C": 3.00, "C+": 3.25}
    rebuild_all_ratings(op.get_bind(), start=old, default=3.00)
