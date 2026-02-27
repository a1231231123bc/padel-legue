from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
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
        """Get or create user by telegram_id. Returns (user, created)."""
        user = await self.get_by_telegram_id(data.telegram_id)
        if user:
            # Update mutable fields only when values actually changed.
            changed = False
            if user.first_name != data.first_name:
                user.first_name = data.first_name
                changed = True
            if user.last_name != data.last_name:
                user.last_name = data.last_name
                changed = True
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
        for field, value in data.model_dump(exclude_none=True).items():
            setattr(user, field, value)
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
    ) -> tuple[User, bool]:
        normalized_username = username.strip().lstrip("@").lower() if username else None
        if normalized_username:
            existing = await self.get_by_username(normalized_username)
            if existing:
                return existing, False

        display_name = (name or "").strip()
        if not display_name:
            display_name = f"@{normalized_username}" if normalized_username else "Участник"

        telegram_id = await self._next_manual_telegram_id()
        user = User(
            telegram_id=telegram_id,
            username=normalized_username,
            first_name=display_name,
            last_name=None,
            photo_url=None,
            role=UserRole.user.value,
            organizer_approved=False,
            is_active=True,
        )
        self._session.add(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user, True
