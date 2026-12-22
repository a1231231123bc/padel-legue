from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import Msg, Text, render
from app.models.notification import Notification
from app.models.user import User


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _base_query(self, user_id: int) -> Select[tuple[Notification]]:
        return (
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
        )

    async def list_by_user(self, user_id: int, limit: int = 100) -> list[Notification]:
        result = await self._session.execute(self._base_query(user_id).limit(limit))
        return list(result.scalars().all())

    async def unread_count(self, user_id: int) -> int:
        result = await self._session.execute(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read == False,  # noqa: E712
            )
        )
        return int(result.scalar_one())

    async def create_many(
        self,
        *,
        user_ids: list[int],
        type: str,
        title: Text,
        body: Text | None = None,
        link_url: str | None = None,
    ) -> None:
        """One row per user. ``Msg`` texts are written in each user's language."""
        unique_user_ids = list({uid for uid in user_ids if uid})
        if not unique_user_ids:
            return
        langs: dict[int, str | None] = {}
        if isinstance(title, Msg) or isinstance(body, Msg):
            rows = await self._session.execute(
                select(User.id, User.language).where(User.id.in_(unique_user_ids))
            )
            langs = {uid: lang for uid, lang in rows.all()}
        self._session.add_all(
            Notification(
                user_id=user_id,
                type=type,
                title=render(title, langs.get(user_id)),
                body=render(body, langs.get(user_id)),
                link_url=link_url,
            )
            for user_id in unique_user_ids
        )
        await self._session.flush()

    async def mark_read(self, *, notification_id: int, user_id: int) -> Notification | None:
        result = await self._session.execute(
            self._base_query(user_id).where(Notification.id == notification_id).limit(1)
        )
        notification = result.scalar_one_or_none()
        if not notification:
            return None
        if not notification.is_read:
            notification.is_read = True
            await self._session.flush()
        return notification

    async def mark_all_read(self, user_id: int) -> int:
        result = await self._session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
            .values(is_read=True)
        )
        await self._session.flush()
        return int(result.rowcount or 0)
