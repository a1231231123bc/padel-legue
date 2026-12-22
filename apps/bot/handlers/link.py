"""Handler for /link - connect organizer's community chat."""

import logging

import httpx
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from config import bot_settings
from i18n import lang_header, lang_of, tr

logger = logging.getLogger(__name__)

router = Router(name="link")


@router.message(Command("link"))
async def cmd_link(message: Message) -> None:
    """Link this group as organizer's community chat for tournament announcements."""
    if not message.from_user:
        return

    chat = message.chat
    lang = lang_of(message.from_user)
    if chat.type not in ("group", "supergroup"):
        await message.reply(
            tr("Добавьте меня в группу или канал вашего комьюнити, затем отправьте /link в этом чате.", lang)
        )
        return

    if not bot_settings.bot_secret:
        await message.reply(
            tr(
                "Функция анонсов в чатах пока не настроена. "
                "Администратору нужно задать BOT_SECRET в окружении бота и бэкенда.",
                lang,
            )
        )
        return

    url = f"{bot_settings.backend_url.rstrip('/')}/api/v1/internal/organizer-community-chat"
    thread_id = getattr(message, "message_thread_id", None)
    payload = {
        "telegram_id": message.from_user.id,
        "chat_id": chat.id,
        "message_thread_id": thread_id,
    }
    headers = {
        "X-Bot-Secret": bot_settings.bot_secret,
        "Content-Type": "application/json",
        **lang_header(message.from_user),
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            if resp.status_code == 200:
                lang = lang_of(message.from_user, resp)
                if resp.json().get("shared"):
                    done = (
                        "✅ Готово! Анонсы всех новых игр будут приходить в эту тему, кто бы их ни создал. Кто записался и кто снялся, напишу в личные сообщения создателю игры."
                        if thread_id
                        else "✅ Готово! Анонсы всех новых игр будут приходить сюда, кто бы их ни создал. Кто записался и кто снялся, напишу в личные сообщения создателю игры."
                    )
                else:
                    done = (
                        "✅ Готово! Анонсы ваших новых игр будут приходить в эту тему. Кто записался и кто снялся, напишу только вам в личные сообщения."
                        if thread_id
                        else "✅ Готово! Анонсы ваших новых игр будут приходить сюда. Кто записался и кто снялся, напишу только вам в личные сообщения."
                    )
                await message.reply(tr(done, lang))
            elif resp.status_code == 403:
                await message.reply(
                    tr("Только организаторы турниров могут привязывать чат. Получите роль организатора в приложении.", lang)
                )
            elif resp.status_code == 404:
                await message.reply(tr("Сначала откройте приложение в Telegram и войдите в него.", lang))
            else:
                logger.warning("Link API error: %s %s", resp.status_code, resp.text)
                await message.reply(tr("Не удалось привязать чат. Попробуйте позже.", lang))
    except httpx.RequestError as e:
        logger.exception("Failed to call backend: %s", e)
        await message.reply(tr("Ошибка связи с сервером. Попробуйте позже.", lang))
