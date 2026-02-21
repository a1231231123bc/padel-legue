"""tournament venue simplification

Revision ID: 0003
Revises: 0002
Create Date: 2026-02-21
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop the booking-linked junction table
    op.drop_table('tournament_courts')

    # Add venue_name and courts_count to tournaments
    op.add_column('tournaments', sa.Column('venue_name', sa.String(200), nullable=False, server_default=''))
    op.add_column('tournaments', sa.Column('courts_count', sa.Integer(), nullable=False, server_default='1'))

    # Remove server defaults (we want them only for the migration fill)
    op.alter_column('tournaments', 'venue_name', server_default=None)
    op.alter_column('tournaments', 'courts_count', server_default=None)


def downgrade() -> None:
    op.drop_column('tournaments', 'courts_count')
    op.drop_column('tournaments', 'venue_name')

    op.create_table(
        'tournament_courts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tournament_id', sa.Integer(), nullable=False),
        sa.Column('booking_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tournament_id', 'booking_id', name='uq_tournament_court'),
    )
