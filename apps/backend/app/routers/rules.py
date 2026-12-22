from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models.site_text import SiteText
from app.models.user import User

router = APIRouter()

RULES_KEY = "rules"


class RulesText(BaseModel):
    text: str = Field(max_length=20_000)


@router.get("", response_model=RulesText)
async def get_rules(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> RulesText:
    """The club rules; an empty text means that nobody has written them yet."""
    row = await db.get(SiteText, RULES_KEY)
    return RulesText(text=row.body if row else "")


@router.put("", response_model=RulesText)
async def save_rules(
    payload: RulesText,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> RulesText:
    text = payload.text.strip()
    await db.merge(SiteText(key=RULES_KEY, body=text))
    await db.commit()
    return RulesText(text=text)
