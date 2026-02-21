"""tournaments

Revision ID: 0002
Revises: 0001
Create Date: 2026-02-21
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- enums ---
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE tournamentformat AS ENUM ('round_robin', 'single_elimination');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
    """)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE tournamentstatus AS ENUM ('draft', 'registration', 'active', 'completed');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
    """)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE matchstatus AS ENUM ('scheduled', 'pending_confirmation', 'completed');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$
    """)

    # --- tournaments ---
    op.create_table(
        'tournaments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('organizer_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('format', sa.String(32), nullable=False),
        sa.Column('status', sa.String(32), nullable=False, server_default='draft'),
        sa.Column('date', sa.String(10), nullable=False),
        sa.Column('start_time', sa.String(8), nullable=False),
        sa.Column('max_participants', sa.Integer(), nullable=False),
        sa.Column('entry_code', sa.String(8), unique=True, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    # cast format to enum
    op.execute("ALTER TABLE tournaments ALTER COLUMN format TYPE tournamentformat USING format::tournamentformat")
    # cast status to enum (drop default first, Postgres requires it)
    op.execute("ALTER TABLE tournaments ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TABLE tournaments ALTER COLUMN status TYPE tournamentstatus USING status::tournamentstatus")
    op.execute("ALTER TABLE tournaments ALTER COLUMN status SET DEFAULT 'draft'")

    # --- tournament_courts ---
    op.create_table(
        'tournament_courts',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tournament_id', sa.Integer(), sa.ForeignKey('tournaments.id'), nullable=False),
        sa.Column('booking_id', sa.Integer(), sa.ForeignKey('bookings.id'), nullable=False),
        sa.UniqueConstraint('tournament_id', 'booking_id', name='uq_tournament_court'),
    )

    # --- tournament_participants ---
    op.create_table(
        'tournament_participants',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tournament_id', sa.Integer(), sa.ForeignKey('tournaments.id'), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('partner_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('seed', sa.Integer(), nullable=True),
        sa.UniqueConstraint('tournament_id', 'user_id', name='uq_tournament_participant'),
    )

    # --- tournament_matches ---
    op.create_table(
        'tournament_matches',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('tournament_id', sa.Integer(), sa.ForeignKey('tournaments.id'), nullable=False),
        sa.Column('court_id', sa.Integer(), sa.ForeignKey('courts.id'), nullable=True),
        sa.Column('round', sa.Integer(), nullable=False),
        sa.Column('match_number', sa.Integer(), nullable=False),
        sa.Column('scheduled_time', sa.String(8), nullable=True),
        sa.Column('team1_player1_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('team1_player2_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('team2_player1_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('team2_player2_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('status', sa.String(32), nullable=False, server_default='scheduled'),
        sa.Column('score_team1', sa.String(50), nullable=True),
        sa.Column('score_team2', sa.String(50), nullable=True),
        sa.Column('winner_team', sa.Integer(), nullable=True),
        sa.Column('submitted_by_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
    )
    op.execute("ALTER TABLE tournament_matches ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TABLE tournament_matches ALTER COLUMN status TYPE matchstatus USING status::matchstatus")
    op.execute("ALTER TABLE tournament_matches ALTER COLUMN status SET DEFAULT 'scheduled'")


def downgrade() -> None:
    op.drop_table('tournament_matches')
    op.drop_table('tournament_participants')
    op.drop_table('tournament_courts')
    op.drop_table('tournaments')
    op.execute("DROP TYPE IF EXISTS matchstatus")
    op.execute("DROP TYPE IF EXISTS tournamentstatus")
    op.execute("DROP TYPE IF EXISTS tournamentformat")
