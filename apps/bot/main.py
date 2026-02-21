import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import bot_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Handlers will be registered here in subsequent stages
# from handlers import start, bookings
# dp.include_router(start.router)
# dp.include_router(bookings.router)


async def main() -> None:
    bot = Bot(
        token=bot_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    logger.info("Starting PadelBook Bot...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
