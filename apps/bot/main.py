import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import bot_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from handlers.attendance_callback import router as attendance_callback_router
from handlers.decline_callback import router as decline_callback_router
from handlers.group_chat import router as group_chat_router
from handlers.join_callback import router as join_callback_router
from handlers.link import router as link_router
from handlers.web_login import router as web_login_router


async def main() -> None:
    bot = Bot(
        token=bot_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(join_callback_router)
    dp.include_router(decline_callback_router)
    dp.include_router(attendance_callback_router)
    dp.include_router(link_router)
    dp.include_router(group_chat_router)
    dp.include_router(web_login_router)

    logger.info("Starting PadelBook Bot...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
