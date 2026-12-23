"""The journal of everything that happens, filled by triggers.

Revision ID: 0047_journal
Revises: 0046_free_games
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0047_journal"
down_revision = "0046_free_games"
branch_labels = None
depends_on = None

# Table -> columns left out of the journal.
TABLES = {
    "users": ("updated_at", "photo_url"),
    "courts": (),
    "bookings": ("updated_at",),
    "booking_players": (),
    "tournaments": (),
    "tournament_participants": (),
    "tournament_matches": (),
    "rating_changes": (),
    "accounting_entries": (),
    "accounting_changes": (),
    "accounting_books": (),
    "late_leaves": (),
    "free_game_grants": (),
    "payments": ("updated_at",),
    "payment_receipts": (),
    "user_wallets": ("updated_at",),
    "wallet_transactions": (),
    "notifications": ("is_read",),
    "outbox": ("attempts", "scheduled_for"),
    "announcement_images": ("data",),
    "site_texts": ("updated_at",),
    "assistant_connections": ("last_used_at",),
}
# Histories of their own that nobody rewrites: no need to copy the past.
NO_SNAPSHOT = {"outbox", "notifications"}

FUNCTIONS = [
    """
    CREATE FUNCTION journal_write(
        tbl text, act text, old_row jsonb, new_row jsonb
    ) RETURNS void LANGUAGE sql AS $$
        INSERT INTO journal (
            source, request_id, actor_id, subject, action, row_id, tournament_id, user_id,
            before, after
        )
        SELECT
            coalesce(nullif(current_setting('journal.source', true), ''), 'server'),
            nullif(current_setting('journal.request', true), ''),
            nullif(current_setting('journal.actor', true), '')::int,
            tbl, act,
            coalesce(r->>'id', r->>'token', r->>'key', r->>'tournament_id', r->>'user_id'),
            CASE
                WHEN tbl = 'tournaments' THEN (r->>'id')::int
                WHEN r->>'reference_type' = 'tournament' THEN (r->>'reference_id')::int
                ELSE (r->>'tournament_id')::int
            END,
            CASE tbl
                WHEN 'users' THEN (r->>'id')::int
                WHEN 'outbox' THEN (
                    SELECT u.id FROM users u
                    WHERE u.telegram_id::text = r->'payload'->>'chat_id'
                )
                ELSE coalesce(r->>'user_id', r->>'player_id')::int
            END,
            old_row, new_row
        FROM (SELECT coalesce(new_row, old_row) AS r) q
    $$
    """,
    """
    CREATE FUNCTION journal_row() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE
        skipped text[] := coalesce(TG_ARGV, '{}');
        old_row jsonb;
        new_row jsonb;
    BEGIN
        IF TG_OP <> 'INSERT' THEN old_row := to_jsonb(OLD) - skipped; END IF;
        IF TG_OP <> 'DELETE' THEN new_row := to_jsonb(NEW) - skipped; END IF;
        IF TG_OP = 'UPDATE' THEN
            SELECT jsonb_object_agg(key, value) INTO old_row
            FROM jsonb_each(old_row) WHERE new_row->key IS DISTINCT FROM value;
            IF old_row IS NULL THEN RETURN NULL; END IF;
        END IF;
        PERFORM journal_write(TG_TABLE_NAME, lower(TG_OP), old_row, new_row);
        RETURN NULL;
    END $$
    """,
    """
    CREATE FUNCTION journal_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        RAISE EXCEPTION 'the journal is append-only';
    END $$
    """,
]
FUNCTION_NAMES = (
    "journal_row()", "journal_write(text, text, jsonb, jsonb)", "journal_append_only()",
)


def trigger_sql() -> list[str]:
    """Also run by the tests, which build the tables without migrations."""
    statements = [
        *FUNCTIONS,
        "CREATE TRIGGER journal_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON journal "
        "FOR EACH STATEMENT EXECUTE FUNCTION journal_append_only()",
    ]
    for table, skipped in TABLES.items():
        args = ", ".join(f"'{c}'" for c in skipped)
        statements.append(
            f"CREATE TRIGGER journal_row AFTER INSERT OR UPDATE OR DELETE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION journal_row({args})"
        )
    return statements


def upgrade() -> None:
    op.create_table(
        "journal",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "at", sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(), nullable=False,
        ),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=True),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("subject", sa.String(32), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("row_id", sa.String(64), nullable=True),
        sa.Column("tournament_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_journal_at", "journal", ["at"])
    op.create_index("ix_journal_subject_row", "journal", ["subject", "row_id"])
    for column in ("request_id", "actor_id", "tournament_id", "user_id"):
        op.create_index(f"ix_journal_{column}", "journal", [column])
    for statement in trigger_sql():
        op.execute(statement)
    # What there is today: the changes are counted from here.
    for table, skipped in TABLES.items():
        if table in NO_SNAPSHOT:
            continue
        columns = "ARRAY[" + ", ".join(f"'{c}'" for c in skipped) + "]::text[]"
        op.execute(
            f"SELECT journal_write('{table}', 'snapshot', NULL, to_jsonb(t) - {columns}) "
            f"FROM {table} t"
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS journal_row ON {table}")
    op.drop_table("journal")
    for name in FUNCTION_NAMES:
        op.execute(f"DROP FUNCTION IF EXISTS {name}")
