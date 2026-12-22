from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models.site_text import SiteText
from app.models.user import User

router = APIRouter()

RULES_KEYS = {"ru": "rules", "en": "rules_en"}


class RulesIn(BaseModel):
    ru: str = Field(max_length=20_000)
    en: str = Field(max_length=20_000)


class RulesOut(BaseModel):
    """None: the admins have not saved anything yet, the app shows its own text."""

    ru: str | None = None
    en: str | None = None


@router.get("", response_model=RulesOut)
async def get_rules(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> RulesOut:
    rows = {lang: await db.get(SiteText, key) for lang, key in RULES_KEYS.items()}
    return RulesOut(**{lang: row.body if row else None for lang, row in rows.items()})


@router.put("", response_model=RulesOut)
async def save_rules(
    payload: RulesIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> RulesOut:
    texts = {lang: getattr(payload, lang).strip() for lang in RULES_KEYS}
    for lang, key in RULES_KEYS.items():
        await db.merge(SiteText(key=key, body=texts[lang]))
    await db.commit()
    return RulesOut(**texts)
