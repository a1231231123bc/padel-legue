"""Handler for /link - connect organizer's community chat."""

import logging

import httpx
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="link")


@router.message(Command("link"))
async def cmd_link(message: Message) -> None:
    """Link this group as organizer's community chat for tournament announcements."""
    if not message.from_user:
        return

    chat = message.chat
    if chat.type not in ("group", "supergroup"):
        await message.reply(
            "Добавьте меня в группу или канал вашего комьюнити, "
            "затем отправьте /link в этом чате."
        )
        return

    if not bot_settings.bot_secret:
        await message.reply(
            "Функция анонсов в чатах пока не настроена. "
            "Администратору нужно задать BOT_SECRET в окружении бота и бэкенда."
        )
        return

    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/organizer-community-chat"
    thread_id = getattr(message, "message_thread_id", None)
    payload = {
        "telegram_id": message.from_user.id,
        "chat_id": chat.id,
        "message_thread_id": thread_id,
    }
    headers = {"X-Bot-Secret": bot_settings.bot_secret, "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                where = "в эту тему" if thread_id else "сюда"
                await message.reply(
                    f"✅ Готово! Анонсы ваших новых игр будут приходить {where}. "
                    f"Кто записался и кто снялся, напишу только вам в личные сообщения."
                )
            elif resp.status_code == 403:
                await message.reply(
                    "Только организаторы турниров могут привязывать чат. "
                    "Получите роль организатора в приложении PadelBook."
                )
            elif resp.status_code == 404:
                await message.reply(
                    "Сначала откройте PadelBook в Telegram и войдите в приложение."
                )
            else:
                logger.warning("Link API error: %s %s", resp.status_code, resp.text)
                await message.reply("Не удалось привязать чат. Попробуйте позже.")
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await message.reply("Ошибка связи с сервером. Попробуйте позже.")
