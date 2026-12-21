"""Global player rating: rating_changes history + move users.rating to 1.0–7.0.

Until now ``users.rating`` was a hidden 5.0 placeholder used only to seed
Mexicano / King of the Court / Escalera. It becomes the public, Lunda-style
global rating on the 1.0–7.0 scale, so every user is reset to the starting
value for their level and then every completed match already played is
replayed in chronological order, so the board is meaningful from day one.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rating_changes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "match_id", sa.Integer(),
            sa.ForeignKey("tournament_matches.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("rating_before", sa.Float(), nullable=False),
        sa.Column("rating_after", sa.Float(), nullable=False),
        sa.Column("delta", sa.Float(), nullable=False),
        sa.Column("won", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            nullable=False, server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "match_id", name="uq_rating_change_user_match"),
    )
    op.create_index("ix_rating_changes_user_id", "rating_changes", ["user_id"])
    op.create_index("ix_rating_changes_match_id", "rating_changes", ["match_id"])
    op.create_index("ix_rating_changes_created_at", "rating_changes", ["created_at"])
    op.create_index("ix_users_rating", "users", ["rating"])

    op.execute(
        """
        UPDATE users SET rating = CASE level
            WHEN 'D-' THEN 2.00
            WHEN 'D'  THEN 2.25
            WHEN 'D+' THEN 2.50
            WHEN 'C-' THEN 2.75
            WHEN 'C'  THEN 3.00
            WHEN 'C+' THEN 3.25
            ELSE 3.00
        END
        """
    )
    _replay_history()


def _replay_history() -> None:
    from app.services.rating import match_rating_update

    conn = op.get_bind()
    ratings = {uid: float(r) for uid, r in conn.execute(sa.text("SELECT id, rating FROM users"))}
    games: dict[int, int] = {}
    matches = conn.execute(sa.text(
        """
        SELECT m.id, m.team1_player1_id, m.team1_player2_id,
               m.team2_player1_id, m.team2_player2_id,
               m.winner_team, m.score_team1, m.score_team2,
               COALESCE(t.completed_at, t.created_at) AS played_at
        FROM tournament_matches m
        JOIN tournaments t ON t.id = m.tournament_id
        WHERE m.status = 'completed'
          AND NOT COALESCE(m.is_walkover, false)
          AND m.winner_team IN (1, 2)
          AND m.team1_player1_id IS NOT NULL AND m.team1_player2_id IS NOT NULL
          AND m.team2_player1_id IS NOT NULL AND m.team2_player2_id IS NOT NULL
        ORDER BY t.date, t.start_time, t.id, m.round, m.match_number, m.id
        """
    )).all()
    insert = sa.text(
        """
        INSERT INTO rating_changes
            (user_id, match_id, rating_before, rating_after, delta, won, created_at)
        VALUES (:uid, :mid, :before, :after, :delta, :won, :at)
        """
    )
    for m in matches:
        t1 = [m.team1_player1_id, m.team1_player2_id]
        t2 = [m.team2_player1_id, m.team2_player2_id]
        if len(set(t1 + t2)) != 4 or any(i not in ratings for i in t1 + t2):
            continue
        new = match_rating_update(
            ratings=ratings, games=games, team1=t1, team2=t2,
            winner_team=m.winner_team,
            score_team1=m.score_team1, score_team2=m.score_team2,
        )
        for uid, after in new.items():
            before = ratings[uid]
            conn.execute(insert, {
                "uid": uid, "mid": m.id, "before": before, "after": after,
                "delta": round(after - before, 4),
                "won": (uid in t1) == (m.winner_team == 1),
                "at": m.played_at,
            })
            ratings[uid] = after
            games[uid] = games.get(uid, 0) + 1
    for uid, r in ratings.items():
        if uid in games:
            conn.execute(sa.text("UPDATE users SET rating = :r WHERE id = :id"), {"r": r, "id": uid})


def downgrade() -> None:
    op.drop_index("ix_users_rating", table_name="users")
    op.drop_index("ix_rating_changes_created_at", table_name="rating_changes")
    op.drop_index("ix_rating_changes_match_id", table_name="rating_changes")
    op.drop_index("ix_rating_changes_user_id", table_name="rating_changes")
    op.drop_table("rating_changes")
    op.execute("UPDATE users SET rating = 5.0")
