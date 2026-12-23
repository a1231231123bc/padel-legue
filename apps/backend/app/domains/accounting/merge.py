"""Join a profile added by hand with the one the player got on opening the app.

An organizer can add somebody by name only. When that person first opens the
app, Telegram gives an id nobody has seen before, so a second profile appears
and the games, fees and balance stay on the first one.
"""

from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.accounting.models import AccountingChange
from app.domains.accounting.service import lock_book
from app.domains.payments.services.wallet import get_or_create_wallet
from app.models.user import User, UserRole

# (table, column): plain references, moved as they are.
_REFERENCES = (
    ("tournament_participants", "user_id"),
    ("tournament_participants", "partner_id"),
    ("tournament_matches", "team1_player1_id"),
    ("tournament_matches", "team1_player2_id"),
    ("tournament_matches", "team2_player1_id"),
    ("tournament_matches", "team2_player2_id"),
    ("tournament_matches", "submitted_by_id"),
    ("rating_changes", "user_id"),
    ("tournaments", "organizer_id"),
    ("bookings", "organizer_id"),
    ("booking_players", "user_id"),
    ("notifications", "user_id"),
    ("payments", "user_id"),
    ("wallet_transactions", "user_id"),
    ("accounting_entries", "player_id"),
    ("late_leaves", "user_id"),
    ("free_game_grants", "user_id"),
    ("player_prices", "user_id"),
)


class MergeError(Exception):
    """The profiles can't be joined; the text is for the admin."""


async def merge_profiles(
    db: AsyncSession, *, manual_id: int, into_id: int, actor_id: int
) -> None:
    """Move everything from the manual profile and erase it. The caller commits."""
    if manual_id == into_id:
        raise MergeError("Это один и тот же профиль")
    users = {
        u.id: u
        for u in await db.scalars(
            select(User).where(User.id.in_([manual_id, into_id])).order_by(User.id).with_for_update()
        )
    }
    manual, player = users.get(manual_id), users.get(into_id)
    if manual is None or player is None:
        raise MergeError("Игрок не найден")
    if manual.telegram_id > 0 or manual.role != UserRole.user.value:
        raise MergeError("Объединить можно только профиль, добавленный вручную")
    if player.telegram_id <= 0:
        raise MergeError("Выберите профиль игрока, который уже заходил в приложение")

    ids = {"old": manual_id, "new": into_id}
    both = await db.scalar(
        text("""
            SELECT t.title FROM tournaments t
            WHERE EXISTS (SELECT 1 FROM tournament_participants p
                          WHERE p.tournament_id = t.id AND p.user_id = :old)
              AND EXISTS (SELECT 1 FROM tournament_participants p
                          WHERE p.tournament_id = t.id AND p.user_id = :new)
            ORDER BY t.id LIMIT 1
        """), ids,
    )
    if both:
        raise MergeError(f"Оба профиля записаны на «{both}». Сначала уберите из игры один из них")

    # The usual lock order: books, then wallets.
    games = await db.scalars(
        text("""
            SELECT tournament_id FROM accounting_entries
            WHERE player_id = :old AND tournament_id IS NOT NULL
            UNION SELECT tournament_id FROM tournament_participants WHERE user_id = :old
            UNION SELECT tournament_id FROM late_leaves WHERE user_id = :old
            ORDER BY 1
        """), ids,
    )
    for tournament_id in games.all():
        await lock_book(db, tournament_id)
    for user_id in sorted((manual_id, into_id)):
        await get_or_create_wallet(db, user_id, for_update=True)

    # Rows that would be there twice.
    await db.execute(text("""
        DELETE FROM late_leaves l WHERE l.user_id = :old AND EXISTS (
            SELECT 1 FROM late_leaves n
            WHERE n.user_id = :new AND n.tournament_id = l.tournament_id)
    """), ids)
    await db.execute(text("""
        DELETE FROM player_prices p WHERE p.user_id = :old AND EXISTS (
            SELECT 1 FROM player_prices n
            WHERE n.user_id = :new AND n.tournament_id = p.tournament_id)
    """), ids)
    await db.execute(text("""
        DELETE FROM booking_players b WHERE b.user_id = :old AND EXISTS (
            SELECT 1 FROM booking_players n
            WHERE n.user_id = :new AND n.booking_id = b.booking_id)
    """), ids)
    for table, column in _REFERENCES:
        await db.execute(text(f"UPDATE {table} SET {column} = :new WHERE {column} = :old"), ids)
    await db.execute(text("""
        UPDATE tournaments SET champion_user_ids = (
            SELECT json_agg(CASE WHEN v::int = :old THEN :new ELSE v::int END ORDER BY n)
            FROM json_array_elements_text(champion_user_ids) WITH ORDINALITY AS c(v, n))
        WHERE json_typeof(champion_user_ids) = 'array' AND EXISTS (
            SELECT 1 FROM json_array_elements_text(champion_user_ids) v WHERE v::int = :old)
    """), ids)
    # Both histories are one now, so the running balance is counted anew.
    await db.execute(text("""
        UPDATE wallet_transactions w SET balance_after = r.balance
        FROM (SELECT id, sum(amount) OVER (ORDER BY id) AS balance
              FROM wallet_transactions WHERE user_id = :new) r
        WHERE w.id = r.id
    """), ids)
    await db.execute(text("DELETE FROM user_wallets WHERE user_id = :old"), ids)

    if not player.games_count:  # nothing of their own yet: the level set by hand counts
        player.level, player.rating = manual.level, manual.rating
    player.games_count += manual.games_count
    player.wins_count += manual.wins_count
    player.gender = player.gender or manual.gender
    db.add(AccountingChange(
        action="merge", before={"title": manual.full_name}, after={"title": player.full_name},
        actor_id=actor_id,
    ))
    await db.flush()
    # A reference missed above makes this fail and undoes the whole merge.
    await db.execute(text("DELETE FROM users WHERE id = :old"), ids)
    db.expunge(manual)
