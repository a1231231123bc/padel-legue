from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.tournament import Tournament
from app.models.user import User, UserLevel, UserRole
from app.schemas.user import UserCreate, UserUpdate


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self._session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        normalized = username.strip().lstrip("@").lower()
        if not normalized:
            return None
        result = await self._session.execute(
            # A player added by hand and later signed in through Telegram has two
            # rows; the one with a real Telegram id is theirs.
            select(User)
            .where(func.lower(User.username) == normalized)
            .order_by(User.telegram_id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def create(self, data: UserCreate) -> User:
        user = User(**data.model_dump())
        self._session.add(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def upsert(self, data: UserCreate) -> tuple[User, bool]:
        """Get or create user by telegram_id. Returns (user, created).
        Use Telegram name/photo only for first creation; existing users keep their edited name.
        """
        user = await self.get_by_telegram_id(data.telegram_id)
        if user:
            # Sync username and photo from Telegram; do NOT overwrite first_name/last_name
            # (user may have edited them in profile)
            changed = False
            if user.username != data.username:
                user.username = data.username
                changed = True
            if user.photo_url != data.photo_url:
                user.photo_url = data.photo_url
                changed = True
            if not user.language and data.language:
                user.language = data.language
                changed = True
            if changed:
                await self._session.flush()
            return user, False
        user = await self._claim_manual_profile(data)
        if user:
            return user, False
        # The Mini App fires several requests at once on first open; each may
        # try to create the same user. Insert inside a savepoint and fall back
        # to the row the concurrent request created.
        try:
            async with self._session.begin_nested():
                user = await self.create(data)
        except IntegrityError:
            user = await self.get_by_telegram_id(data.telegram_id)
            if user is None:
                raise
            return user, False
        return user, True

    async def _claim_manual_profile(self, data: UserCreate) -> User | None:
        """An organizer added this person by @username before they opened the app.

        Take that profile over, with its games and balance, instead of making a
        second one. Without a username an admin joins the two by hand.
        """
        username = (data.username or "").strip().lower()
        if not username or data.telegram_id <= 0:
            return None
        found = (await self._session.scalars(
            select(User)
            .where(
                func.lower(User.username) == username,
                User.telegram_id < 0,
                User.role == UserRole.user.value,
                User.is_active,
            )
            .with_for_update()
        )).all()
        if len(found) != 1:
            return None
        user = found[0]
        user.telegram_id = data.telegram_id
        user.username = data.username
        user.photo_url = data.photo_url
        user.language = user.language or data.language
        if user.first_name.startswith("@") and data.first_name:  # no name was given
            user.first_name, user.last_name = data.first_name, data.last_name
        await self._session.flush()
        return user

    async def update(self, user: User, data: UserUpdate) -> User:
        dumped = data.model_dump(exclude_unset=True)
        for field, value in dumped.items():
            setattr(user, field, value)
        # When unlinking community chat, also clear thread
        if "community_chat_id" in dumped and dumped["community_chat_id"] is None:
            user.community_chat_thread_id = None
            if settings.community_chat_shared and user.can_link_community_chat:
                await self._forget_other_chats(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def _forget_other_chats(self, user: User) -> None:
        await self._session.execute(
            update(User)
            .where(User.id != user.id, User.community_chat_id.is_not(None))
            .values(community_chat_id=None, community_chat_thread_id=None)
        )

    async def community_chat(self, organizer: User | None) -> tuple[int, int | None] | None:
        """(chat, topic) where this organizer's games are announced."""
        if organizer is None:
            return None
        owner: User | None = organizer
        if not organizer.community_chat_id and settings.community_chat_shared:
            linked = await self._session.scalars(
                select(User).where(User.community_chat_id.is_not(None)).order_by(User.id)
            )
            # The profile API lets any player set the field, so check the role.
            owner = next((u for u in linked if u.can_link_community_chat), None)
        if owner is None or not owner.community_chat_id:
            return None
        return owner.community_chat_id, owner.community_chat_thread_id

    async def link_community_chat(self, user: User, chat_id: int, thread_id: int | None) -> None:
        previous = await self.community_chat(user)
        shared = settings.community_chat_shared
        if previous and previous[0] != chat_id:
            # Posts in the old chat: their message ids mean nothing in the new one.
            stmt = update(Tournament).values(community_announcement_message_id=None)
            if not shared:
                stmt = stmt.where(Tournament.organizer_id == user.id)
            await self._session.execute(stmt)
        if shared:
            await self._forget_other_chats(user)
        user.community_chat_id = chat_id
        user.community_chat_thread_id = thread_id
        await self._session.flush()

    async def move_community_chat(self, old_id: int, new_id: int) -> None:
        owners = select(User.id).where(User.community_chat_id == old_id)
        stmt = update(Tournament).values(community_announcement_message_id=None)
        if settings.community_chat_shared:
            stmt = stmt.where(owners.exists())
        else:
            stmt = stmt.where(Tournament.organizer_id.in_(owners))
        await self._session.execute(stmt.execution_options(synchronize_session=False))
        await self._session.execute(
            update(User).where(User.community_chat_id == old_id).values(community_chat_id=new_id)
        )

    async def _next_manual_telegram_id(self) -> int:
        result = await self._session.execute(
            select(func.min(User.telegram_id)).where(User.telegram_id < 0)
        )
        min_existing = result.scalar_one_or_none()
        if min_existing is None:
            return -1
        return int(min_existing) - 1

    async def get_or_create_manual_participant(
        self,
        *,
        username: str | None,
        name: str | None,
        level: str | None = None,
    ) -> tuple[User, bool]:
        normalized_username = username.strip().lstrip("@").lower() if (username and username.strip()) else None
        if normalized_username:
            existing = await self.get_by_username(normalized_username)
            if existing:
                # ``level`` describes a new player: changing it here would
                # also reset the rating this player has earned.
                return existing, False

        display_name = (name or "").strip()
        if not display_name:
            display_name = f"@{normalized_username}" if normalized_username else "Участник"

        user_level = level if level and level in ('D-', 'D', 'D+', 'C-', 'C', 'C+') else UserLevel.c.value
        telegram_id = await self._next_manual_telegram_id()
        user = User(
            telegram_id=telegram_id,
            username=normalized_username,
            first_name=display_name,
            last_name=None,
            photo_url=None,
            level=user_level,
            role=UserRole.user.value,
            organizer_approved=False,
            is_active=True,
        )
        self._session.add(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user, True

    async def delete(self, user_id: int) -> None:
        """Delete user and all dependent records (FK cleanup)."""
        # Nullify player refs in all tournament matches (no CASCADE on these FKs)
        await self._session.execute(
            text("""
                UPDATE tournament_matches SET
                    team1_player1_id = NULLIF(team1_player1_id, :uid),
                    team1_player2_id = NULLIF(team1_player2_id, :uid),
                    team2_player1_id = NULLIF(team2_player1_id, :uid),
                    team2_player2_id = NULLIF(team2_player2_id, :uid),
                    submitted_by_id = NULLIF(submitted_by_id, :uid)
                WHERE team1_player1_id = :uid OR team1_player2_id = :uid
                   OR team2_player1_id = :uid OR team2_player2_id = :uid
                   OR submitted_by_id = :uid
            """),
            {"uid": user_id},
        )
        await self._session.execute(
            text("UPDATE tournament_participants SET partner_id = NULL WHERE partner_id = :uid"),
            {"uid": user_id},
        )
        await self._session.execute(
            text("DELETE FROM tournament_participants WHERE user_id = :uid"),
            {"uid": user_id},
        )
        await self._session.execute(text("DELETE FROM notifications WHERE user_id = :uid"), {"uid": user_id})
        await self._session.execute(text("DELETE FROM booking_players WHERE user_id = :uid"), {"uid": user_id})
        await self._session.execute(text("DELETE FROM bookings WHERE organizer_id = :uid"), {"uid": user_id})

        # For tournaments owned by this user: delete children first (no CASCADE on FK)
        owned = await self._session.execute(
            text("SELECT id FROM tournaments WHERE organizer_id = :uid"), {"uid": user_id}
        )
        owned_ids = [row[0] for row in owned.fetchall()]
        if owned_ids:
            await self._session.execute(
                text("DELETE FROM tournament_matches WHERE tournament_id = ANY(:ids)"),
                {"ids": owned_ids},
            )
            await self._session.execute(
                text("UPDATE tournament_participants SET partner_id = NULL WHERE tournament_id = ANY(:ids)"),
                {"ids": owned_ids},
            )
            await self._session.execute(
                text("DELETE FROM tournament_participants WHERE tournament_id = ANY(:ids)"),
                {"ids": owned_ids},
            )
            await self._session.execute(
                text("DELETE FROM tournaments WHERE id = ANY(:ids)"),
                {"ids": owned_ids},
            )

        await self._session.execute(text("DELETE FROM users WHERE id = :uid"), {"uid": user_id})
