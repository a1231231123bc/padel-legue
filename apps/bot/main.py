import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BotCommand

from config import bot_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from handlers.attendance_callback import router as attendance_callback_router
from handlers.decline_callback import router as decline_callback_router
from handlers.group_chat import router as group_chat_router
from handlers.join_callback import router as join_callback_router
from handlers.language import router as language_router
from handlers.link import router as link_router
from handlers.receipts import router as receipts_router
from handlers.web_login import router as web_login_router
from journal import IncomingJournal, OutgoingJournal, worker


async def add_language_command(bot: Bot) -> None:
    """Put /language in the bot menu, keeping any commands already set in BotFather."""
    for code in (None, "ru", "en"):
        try:
            commands = await bot.get_my_commands(language_code=code)
            if code and not commands:
                continue  # no list for this language: Telegram shows the default one
            if any(c.command == "language" for c in commands):
                continue
            await bot.set_my_commands(
                [*commands, BotCommand(command="language", description="Язык / Language")],
                language_code=code,
            )
        except TelegramAPIError as exc:  # the menu is a nicety, never block start-up
            logger.warning("Could not add /language to the menu: %s", exc)


async def main() -> None:
    bot = Bot(
        token=bot_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    if bot_settings.bot_secret:
        dp.update.outer_middleware(IncomingJournal())
        bot.session.middleware(OutgoingJournal())
        journal_task = asyncio.create_task(worker())  # noqa: F841 — keeps the task alive
    dp.include_router(join_callback_router)
    dp.include_router(decline_callback_router)
    dp.include_router(attendance_callback_router)
    dp.include_router(link_router)
    dp.include_router(group_chat_router)
    dp.include_router(web_login_router)
    dp.include_router(receipts_router)
    dp.include_router(language_router)  # after those with their own /start links

    await add_language_command(bot)
    logger.info("Starting PadelBook Bot...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
