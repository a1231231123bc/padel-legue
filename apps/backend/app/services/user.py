from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserOut, UserUpdate


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = UserRepository(session)

    async def get_or_create(self, data: UserCreate) -> tuple[UserOut, bool]:
        user, created = await self._repo.upsert(data)
        return UserOut.model_validate(user), created

    async def get_by_telegram_id(self, telegram_id: int) -> UserOut:
        user = await self._repo.get_by_telegram_id(telegram_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return UserOut.model_validate(user)

    async def get_by_id(self, user_id: int) -> User:
        user = await self._repo.get_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        return user

    async def update(self, user_id: int, data: UserUpdate) -> UserOut:
        user = await self.get_by_id(user_id)
        updated = await self._repo.update(user, data)
        return UserOut.model_validate(updated)

    async def delete(self, user_id: int) -> None:
        await self._repo.delete(user_id)
