"""Internal API for bot-to-backend communication."""

import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import UserRole
from app.repositories.user import UserRepository

logger = logging.getLogger(__name__)

router = APIRouter()


class OrganizerCommunityChatBody(BaseModel):
    telegram_id: int
    chat_id: int
    message_thread_id: int | None = None


def _verify_bot_secret(x_bot_secret: str | None = Header(None, alias="X-Bot-Secret")) -> None:
    if not settings.bot_secret:
        raise HTTPException(status_code=503, detail="Bot integration not configured")
    if x_bot_secret != settings.bot_secret:
        raise HTTPException(status_code=401, detail="Invalid bot secret")


@router.post("/organizer-community-chat")
async def set_organizer_community_chat(
    body: OrganizerCommunityChatBody,
    _: None = Depends(_verify_bot_secret),
    db: AsyncSession = Depends(get_db),
):
    """Link a group/channel chat to an organizer. Called by the bot when /link is used."""
    repo = UserRepository(db)
    user = await repo.get_by_telegram_id(body.telegram_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role not in (UserRole.organizer.value, UserRole.admin.value, UserRole.superadmin.value):
        raise HTTPException(status_code=403, detail="Only organizers can link community chat")
    if not user.organizer_approved and user.role == UserRole.organizer.value:
        raise HTTPException(status_code=403, detail="Organizer not approved")
    user.community_chat_id = body.chat_id
    user.community_chat_thread_id = body.message_thread_id
    await db.commit()
    return {"ok": True, "chat_id": body.chat_id}
