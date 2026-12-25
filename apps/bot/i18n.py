"""Bot replies in Russian or English.

The player's language comes from the backend (their choice in the app) when a
response carries it, else from their Telegram client. The Russian text is the
key, as in the backend (app/i18n.py) and the Mini App (src/i18n).
"""

from __future__ import annotations

import httpx
from aiogram.types import User

_RU_LIKE = {"ru", "uk", "be", "kk", "uz", "ky", "tg", "hy", "az", "ka"}


def normalize_lang(code: str | None) -> str | None:
    if not code:
        return None
    short = code.strip().lower()[:2]
    if short in ("ru", "en"):
        return short
    return "ru" if short in _RU_LIKE else "en"


def lang_of(user: User | None, resp: httpx.Response | None = None) -> str:
    """Saved app language from a backend response, else the Telegram client's."""
    if resp is not None:
        try:
            saved = normalize_lang(resp.json().get("language"))
        except Exception:  # not JSON
            saved = None
        if saved:
            return saved
    return normalize_lang(getattr(user, "language_code", None)) or "ru"


def lang_header(user: User | None) -> dict[str, str]:
    """Header so backend errors come back in the player's language."""
    return {"X-Lang": normalize_lang(getattr(user, "language_code", None)) or "ru"}


def tr(ru: str, lang: str | None, **values: object) -> str:
    text = EN.get(ru, ru) if lang == "en" else ru
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


EN: dict[str, str] = {
    # /language, /start
    "Здесь будут приходить записи на игры и напоминания.":
        "Game sign-ups and reminders will arrive here.",
    "👇 Чтобы записаться на игру, нажмите «Открыть».": "👇 To sign up for a game, tap “Open”.",
    "Открыть": "Open",
    "Готово": "Done",
    "✅ Язык: английский. Бот, уведомления и приложение теперь на английском.":
        "✅ Language: English. The bot, notifications and the app are now in English.",
    "Ошибка": "Error",
    "Неверная ссылка": "Invalid link",
    "Сервис временно недоступен": "The service is temporarily unavailable",
    "Сервис временно недоступен. Попробуйте позже.": "The service is temporarily unavailable. Please try again later.",
    "Турнир не найден": "Tournament not found",
    "Ошибка связи. Попробуйте позже.": "Connection error. Please try again later.",
    "Ошибка связи с сервером. Попробуйте позже.": "Could not reach the server. Please try again later.",
    # join
    "✅ Вы записаны! Вам пришло уведомление в ЛС.": "✅ You're signed up! Check your direct messages.",
    "Вы уже в списке!": "You're already on the list!",
    "Не удалось записаться. Попробуйте позже.": "Could not sign you up. Please try again later.",
    # decline
    "Вы вышли из турнира.": "You left the tournament.",
    "❌ Вы отказались от участия в турнире.": "❌ You declined the tournament.",
    "Не удалось выйти. Попробуйте позже.": "Could not leave. Please try again later.",
    # attendance
    "Не удалось сохранить ответ. Попробуйте позже.": "Could not save your answer. Please try again later.",
    "✅ Участие подтверждено. До встречи на корте!": "✅ Confirmed. See you on court!",
    "❌ Вы отменили запись.": "❌ You cancelled your sign-up.",
    "Вы не записаны или турнир уже начался": "You're not signed up, or the tournament has already started",
    # /link
    "Добавьте меня в группу или канал вашего комьюнити, затем отправьте /link в этом чате.":
        "Add me to your community group or channel, then send /link in that chat.",
    "Функция анонсов в чатах пока не настроена. Администратору нужно задать BOT_SECRET в окружении бота и бэкенда.":
        "Chat announcements aren't set up yet. An admin needs to set BOT_SECRET for the bot and the backend.",
    "✅ Готово! Анонсы ваших новых игр будут приходить в эту тему. Кто записался и кто снялся, напишу только вам в личные сообщения.":
        "✅ Done! Announcements of your new games will be posted in this topic. Sign-ups and drop-outs go only to you, in direct messages.",
    "✅ Готово! Анонсы ваших новых игр будут приходить сюда. Кто записался и кто снялся, напишу только вам в личные сообщения.":
        "✅ Done! Announcements of your new games will be posted here. Sign-ups and drop-outs go only to you, in direct messages.",
    "✅ Готово! Анонсы всех новых игр будут приходить в эту тему, кто бы их ни создал. Кто записался и кто снялся, напишу в личные сообщения создателю игры.":
        "✅ Done! Announcements of all new games will be posted in this topic, whoever creates them. Sign-ups and drop-outs go to the game's creator in direct messages.",
    "✅ Готово! Анонсы всех новых игр будут приходить сюда, кто бы их ни создал. Кто записался и кто снялся, напишу в личные сообщения создателю игры.":
        "✅ Done! Announcements of all new games will be posted here, whoever creates them. Sign-ups and drop-outs go to the game's creator in direct messages.",
    "✅ Группа «{title}» подключена. Анонсы всех новых игр будут приходить туда, как только вы откроете запись.":
        "✅ The group “{title}” is connected. Announcements of all new games will be posted there as soon as sign-up opens.",
    "Только организаторы турниров могут привязывать чат. Получите роль организатора в приложении.":
        "Only tournament organizers can link a chat. Get the organizer role in the app.",
    "Сначала откройте приложение в Telegram и войдите в него.": "First open the app in Telegram and sign in.",
    "Не удалось привязать чат. Попробуйте позже.": "Could not link the chat. Please try again later.",
    # web login (accounting site)
    "Ссылка для входа устарела. Откройте сайт и начните вход заново.":
        "The sign-in link has expired. Open the site and start again.",
    "✅ Вы вошли. Вернитесь в браузер, страница откроется сама.":
        "✅ You're signed in. Go back to the browser, the page will open by itself.",
    "Вход отменён. Если это были вы, начните вход на сайте заново.":
        "Sign-in cancelled. If it was you, start again on the site.",
    "Бухгалтерия доступна только администраторам.": "Accounting is for admins only.",
    "Вход в бухгалтерию на сайте. Какое число сейчас у вас на экране?\n\nЕсли вы не открывали сайт, нажмите «Это не я».":
        "Signing in to the accounting site. Which number is on your screen?\n\nIf you didn't open the site, tap “Not me”.",
    "Это не я": "Not me",
    # receipts
    "Не удалось обработать чек. Попробуйте позже.": "Could not process the receipt. Please try again later.",
    "Пришлите сюда фото, скриншот или PDF чека. На нём должны быть видны сумма, валюта и дата.":
        "Send a photo, screenshot or PDF of the receipt here. The amount, currency and date must be visible.",
    "Нужен чек: фото, скриншот или PDF.": "Please send a receipt: a photo, screenshot or PDF.",
    "Файл больше 10 МБ. Пришлите скриншот чека.": "The file is over 10 MB. Send a screenshot of the receipt.",
}
