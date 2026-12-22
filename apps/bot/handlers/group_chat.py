"""The bot is added to a group, or the group changes its id."""

import logging

import httpx
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import JOIN_TRANSITION, ChatMemberUpdatedFilter
from aiogram.types import ChatMemberUpdated, Message

from config import bot_settings
from i18n import lang_of, tr

logger = logging.getLogger(__name__)

router = Router(name="group_chat")


async def _post(path: str, payload: dict) -> httpx.Response | None:
    if not bot_settings.bot_secret:
        return None
    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/{path}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await client.post(url, json=payload, headers={"X-Bot-Secret": bot_settings.bot_secret})
    except httpx.RequestError:
        logger.exception("Failed to call backend: %s", path)
        return None


@router.my_chat_member(
    ChatMemberUpdatedFilter(JOIN_TRANSITION), F.chat.type.in_({"group", "supergroup"})
)
async def added_to_group(event: ChatMemberUpdated, bot: Bot) -> None:
    """An admin added the bot: link the group without /link.

    Silent in the group itself, which gets announcements only.
    """
    user = event.from_user
    resp = await _post(
        "organizer-community-chat",
        {"telegram_id": user.id, "chat_id": event.chat.id, "auto": True},
    )
    if resp is None or resp.status_code != 200 or not resp.json().get("ok"):
        logger.info("Group not linked automatically: %s", resp.status_code if resp is not None else "no answer")
        return
    text = tr(
        "✅ Группа «{title}» подключена. Анонсы всех новых игр будут приходить туда, как только вы откроете запись.",
        lang_of(user, resp),
        title=event.chat.title or "",
    )
    try:
        await bot.send_message(user.id, text, parse_mode=None)
    except TelegramAPIError:  # they never started the bot
        logger.info("Could not confirm the linked group in a direct message")


@router.message(F.migrate_to_chat_id)
async def group_became_supergroup(message: Message) -> None:
    await _post(
        "community-chat-moved",
        {"old_chat_id": message.chat.id, "new_chat_id": message.migrate_to_chat_id},
    )
