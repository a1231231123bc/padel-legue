"""Handlers for /help and /about — short manual + FAQ."""

from __future__ import annotations

import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from config import bot_settings

logger = logging.getLogger(__name__)

router = Router(name="help")


def _open_app_keyboard() -> InlineKeyboardMarkup:
    base = bot_settings.webapp_url.rstrip("/") or "https://padelbook.ae"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎾 Открыть PadelBook",
                    web_app=WebAppInfo(url=f"{base}/"),
                ),
            ],
        ],
    )


_HELP_TEXT = (
    "<b>PadelBook — справка</b>\n\n"
    "<b>Команды бота</b>\n"
    "• /start — открыть приложение\n"
    "• /help — эта справка\n"
    "• /about — о приложении\n"
    "• /link — привязать групповой чат комьюнити "
    "(только для организаторов, отправьте команду в нужном чате)\n\n"
    "<b>Как это работает</b>\n"
    "• <b>Турниры.</b> Откройте приложение → вкладка «Турниры» → выберите турнир и нажмите «Записаться». "
    "Если у турнира есть взнос, сразу появится кнопка «Оплатить».\n"
    "• <b>Запись из чата.</b> Когда организатор публикует анонс в комьюнити-чате, "
    "под ним есть кнопка «Записаться» — нажмите её, и я добавлю вас в участники. "
    "Дальше пришлю в личку ссылку на оплату.\n"
    "• <b>Оплата.</b> Оплата проходит через Ziina. После успешного платежа "
    "ваш статус автоматически обновится и в приложении, и в анонсе.\n"
    "• <b>Лист ожидания.</b> Если основной состав заполнен, вас поставят в waitlist. "
    "Когда место освободится — пришлю личное сообщение с запросом подтверждения.\n"
    "• <b>Результаты матчей.</b> Любой из участников может внести счёт; "
    "вторая команда подтверждает. Организатор турнира может сразу зафиксировать результат.\n\n"
    "<b>Если что-то не работает</b>\n"
    "• Перезайдите в приложение через кнопку ниже.\n"
    "• Проверьте, что у вас актуальная версия Telegram.\n"
    "• Напишите организатору турнира — он подскажет."
)


_ABOUT_TEXT = (
    "<b>О PadelBook</b> 🎾\n\n"
    "Telegram Mini App для падел-сообщества: бронирования кортов, турниры разных форматов "
    "(круговой, олимпийка, американо, мексикано, король корта, парные матчи, social games), "
    "лист ожидания, оплата участия и автоматический подсчёт статистики.\n\n"
    "Откройте приложение кнопкой ниже — там вкладки «Главная», «Турниры» и «Профиль»."
)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    if not message.from_user:
        return
    await message.answer(_HELP_TEXT, reply_markup=_open_app_keyboard())


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    if not message.from_user:
        return
    await message.answer(_ABOUT_TEXT, reply_markup=_open_app_keyboard())
