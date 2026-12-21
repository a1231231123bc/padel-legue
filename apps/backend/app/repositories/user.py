from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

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
            select(User).where(func.lower(User.username) == normalized)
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
            if changed:
                await self._session.flush()
            return user, False
        user = await self.create(data)
        return user, True

    async def update(self, user: User, data: UserUpdate) -> User:
        dumped = data.model_dump(exclude_unset=True)
        for field, value in dumped.items():
            setattr(user, field, value)
        # When unlinking community chat, also clear thread
        if "community_chat_id" in dumped and dumped["community_chat_id"] is None:
            user.community_chat_thread_id = None
        await self._session.flush()
        await self._session.refresh(user)
        return user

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
                # A real account: its level is the player's own, an organiser
                # adding them to a tournament must not rewrite it.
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
        """Close an account.

        The row is anonymised, not removed: matches, tournaments, payments
        and rating history are shared with other players and must survive.
        Personal data (name, username, photo, phone, Telegram link, sign-in
        identities, notifications) is erased, the player is taken out of
        tournaments that have not started (entry fee goes back to the
        wallet first). Raises ``ValueError`` while the user still runs a
        tournament that is open or in progress.
        """
        from app.repositories.tournament import TournamentRepository

        user = await self.get_by_id(user_id)
        if user is None:
            return

        live = (await self._session.execute(
            text(
                "SELECT count(*) FROM tournaments WHERE organizer_id = :uid "
                "AND status::text IN ('registration', 'active')"
            ),
            {"uid": user_id},
        )).scalar_one()
        if live:
            raise ValueError(
                "Сначала завершите или отмените свои турниры — в них записаны игроки"
            )

        upcoming = (await self._session.execute(
            text(
                "SELECT tp.tournament_id FROM tournament_participants tp "
                "JOIN tournaments t ON t.id = tp.tournament_id "
                "WHERE tp.user_id = :uid AND t.status::text IN ('draft', 'registration')"
            ),
            {"uid": user_id},
        )).scalars().all()
        tournaments = TournamentRepository(self._session)
        for tournament_id in upcoming:
            tournament = await tournaments.get(tournament_id)
            if tournament is not None:
                await tournaments.leave(tournament, user_id)  # refunds + promotes waitlist

        await self._session.execute(text("DELETE FROM notifications WHERE user_id = :uid"), {"uid": user_id})
        await self._session.execute(text("DELETE FROM auth_identities WHERE user_id = :uid"), {"uid": user_id})
        await self._session.execute(text("DELETE FROM device_tokens WHERE user_id = :uid"), {"uid": user_id})

        user.first_name = "Игрок удалён"
        user.last_name = None
        user.username = None
        user.photo_url = None
        user.phone = None
        user.city = None
        user.telegram_id = None
        user.community_chat_id = None
        user.community_chat_thread_id = None
        user.role = UserRole.user.value
        user.organizer_approved = False
        user.is_active = False
        await self._session.flush()
