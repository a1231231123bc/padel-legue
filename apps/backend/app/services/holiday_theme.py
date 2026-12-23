"""The holiday theme of the app: who sees it is picked by one person."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.site_text import SiteText
from app.models.user import User
from app.schemas.user import ThemeScope

THEME_KEY = "holiday_theme"


def can_switch_theme(user: User) -> bool:
    return user.telegram_id in settings.theme_telegram_ids_set


async def get_theme_scope(session: AsyncSession) -> ThemeScope:
    row = await session.get(SiteText, THEME_KEY)
    if row and row.body == "me":
        return "me"
    if row and row.body == "all":
        return "all"
    return "off"


async def set_theme_scope(session: AsyncSession, scope: ThemeScope) -> None:
    await session.merge(SiteText(key=THEME_KEY, body=scope))
