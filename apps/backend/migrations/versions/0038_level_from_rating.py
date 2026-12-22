"""Profile level follows the rating: set every users.level from users.rating.

From now on level and rating are one scale (club table): a match that moves
the rating also moves the level, and picking a level moves the rating into
that level's band. This revision aligns existing players once. Ratings are
not changed. B ratings (4.75+) keep C+ as the profile level for now.

Downgrade is a no-op: the previous self-assessed levels are not kept.

Revision ID: 0038_level_from_rating
Revises: 0037_player_balance
Create Date: 2026-12-22
"""

import sqlalchemy as sa
from alembic import op

revision = "0038_level_from_rating"
down_revision = "0037_player_balance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.services.rating import sync_levels_sql

    op.get_bind().execute(sa.text(sync_levels_sql()))


def downgrade() -> None:
    pass
