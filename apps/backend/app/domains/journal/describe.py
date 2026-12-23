"""A journal row in plain Russian, for the accounting site."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from html import unescape
from typing import Any

from app.config import settings
from app.domains.journal.models import JournalEvent

Data = Mapping[str, Any]


@dataclass
class Line:
    title: str
    details: str = ""
    # Bookkeeping of the app itself: hidden on the screen until asked for.
    service: bool = False


@dataclass
class Names:
    users: Mapping[int, str]
    tournaments: Mapping[int, str]

    def user(self, user_id: Any) -> str:
        return self.users.get(user_id) or (f"игрок №{user_id}" if user_id else "никто")


AREAS: dict[str, tuple[str, ...]] = {
    "money": (
        "accounting_entries", "accounting_books", "accounting_changes", "payments",
        "payment_receipts", "wallet_transactions", "user_wallets", "free_game_grants",
        "late_leaves", "player_prices", "unpaid",
    ),
    "signups": ("tournament_participants",),
    "games": ("tournaments", "tournament_matches", "rating_changes", "announcement_images"),
    "bot": ("bot_in", "bot_out", "outbox", "notifications"),
    "refusals": ("request",),
}

_SOURCES = {
    "app": "приложение", "bot": "бот", "site": "бухгалтерия", "assistant": "ИИ-ассистент",
    "payment": "Ziina", "auto": "автоматически", "server": "напрямую на сервере",
}
_STATUS = {
    "draft": "черновик", "registration": "запись открыта", "active": "идёт",
    "completed": "завершена", "cancelled": "отменена",
}
_PLACE = {"confirmed": "в составе", "waitlisted": "в листе ожидания", "invited": "приглашён с листа ожидания"}
_PAYMENT = {
    "created": "создан", "requires_payment": "ждёт оплаты", "requires_action": "ждёт подтверждения",
    "pending": "в обработке", "completed": "оплачен", "failed": "не прошёл",
    "cancelled": "отменён", "refunded": "возвращён",
}
_RECEIPT = {
    "which_game": "ждём, за какую игру", "review": "ждёт решения админа",
    "accepted": "принят", "rejected": "отклонён",
}
_CATEGORY = {
    "courts": "корты", "balls": "мячи", "prizes": "призы", "photo": "фото и видео",
    "food": "вода и еда", "other": "другое",
}
_FIELDS = {
    "title": "название", "date": "дата", "start_time": "начало", "venue_name": "место",
    "courts_count": "кортов", "court_numbers": "номера кортов", "max_participants": "мест",
    "min_level": "уровень от", "max_level": "уровень до", "format": "формат",
    "description": "описание", "organizer_id": "организатор", "status": "статус",
    "participation_price_aed": "цена", "payment_link": "ссылка на оплату", "rounds": "раундов",
    "score_entry": "кто вносит счёт", "mixed_pairs": "микс", "amount": "сумма",
    "category": "категория", "is_paid": "оплачено", "occurred_on": "дата", "due_on": "срок",
    "has_receipt": "чек", "tournament_id": "игра", "first_name": "имя", "last_name": "фамилия",
    "username": "ник", "level": "уровень", "rating": "рейтинг", "role": "роль",
    "gender": "пол", "language": "язык", "god_mode": "режим бога", "is_active": "активен",
    "organizer_approved": "организатор одобрен", "community_chat_id": "группа в Telegram",
    "community_chat_thread_id": "тема в группе", "partner_id": "партнёр",
    "valid_until": "срок", "games": "игр",
}


def source_name(source: str) -> str:
    return _SOURCES.get(source, source)


def aed(fils: Any) -> str:
    return f"{(fils or 0) / 100:.10g} AED"


def _value(value: Any) -> str:
    if value is None or value == "":
        return "нет"
    if isinstance(value, bool):
        return "да" if value else "нет"
    text = str(value)
    return text if len(text) <= 80 else text[:80] + "…"


def _plain(text: Any) -> str:
    """A bot message without its HTML."""
    return unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _pairs(before: Data, after: Data, skip: tuple[str, ...] = ()) -> str:
    parts = []
    for key, old in before.items():
        new = after.get(key)
        if key in skip or key.endswith("_at"):
            continue
        if isinstance(old, dict) or isinstance(new, dict):
            old, new = old or {}, new or {}
            changed = {k: old.get(k) for k in {**old, **new} if old.get(k) != new.get(k)}
            if inner := _pairs(changed, new):
                parts.append(inner)
            continue
        if key in ("amount",):
            old, new = aed(old), aed(new)
        parts.append(f"{_FIELDS.get(key, key)}: было {_value(old)}, стало {_value(new)}")
    return "; ".join(parts)


def _entry_name(row: Data) -> str:
    kind, amount = row.get("kind"), row.get("amount") or 0
    if kind == "fee":
        if row.get("free_grant_id"):
            return "Взнос закрыт бесплатной игрой"
        if not amount:
            return "Остаток взноса прощён"
        how = (
            "с баланса" if row.get("from_balance")
            else f"на {settings.ziina_name(row['ziina_account'])}" if row.get("ziina_account")
            else "наличными"
        )
        return f"Взнос {how}: {aed(amount)}"
    name = {
        "income": "Доход", "expense": "Расход",
        "deposit": "Наличные на баланс игрока", "payout": "Возврат с баланса наличными",
    }.get(str(kind), str(kind))
    return f"{name}: {aed(amount)}"


def _entries(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    facts = [row.get("title") or ""]
    if row.get("kind") == "expense":
        facts.append(_CATEGORY.get(row.get("category") or "", ""))
    if e.action == "insert":
        if not row.get("is_paid"):
            facts.append("ещё не оплачено")
        return Line(_entry_name(row), ", ".join(filter(None, facts)))
    details = ", ".join(filter(None, facts))
    if e.action == "update" and before.get("deleted_at", "") is None:
        return Line(f"Отменена запись. {_entry_name(row)}", details)
    if e.action == "update" and before.get("is_paid") is False and after.get("is_paid"):
        return Line(f"Теперь оплачено. {_entry_name(row)}", details)
    return Line(f"Исправлена запись. {_entry_name(row)}", "; ".join(filter(None, (details, _pairs(before, after)))))


def _books(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    if "closed_at" in before:
        return Line("Игра закрыта в бухгалтерии" if after.get("closed_at") else "Игра снова открыта в бухгалтерии")
    if before.get("reminded_at", after.get("reminded_at")) != after.get("reminded_at"):
        return Line("Должникам отправлено напоминание")
    if "plan" in before or "plan_saved_at" in before:
        return Line("Сохранён план расходов")
    return Line("Заведена страница игры в бухгалтерии", service=True)


def _payments(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    status = _PAYMENT.get(str(row.get("status")), str(row.get("status")))
    title = f"Платёж {aed(row.get('amount'))}: {status}"
    details = str(row.get("error_message") or "")
    if e.action == "update" and "status" not in before:
        return Line(title, _pairs(before, after), service=True)
    if e.action == "update":
        old = str(before["status"])
        details = "; ".join(filter(None, (f"был {_PAYMENT.get(old, old)}", details)))
    return Line(title, details)


def _receipts(e: JournalEvent, before: Data, after: Data, names: Names) -> Line:
    row = after or before
    what = "«Я оплатил(а)» без чека" if row.get("file_kind") == "none" else "Чек об оплате"
    problems = ", ".join(str(p) for p in row.get("problems") or [])
    status = _RECEIPT.get(str(row.get("status")), str(row.get("status")))
    if e.action == "update" and "status" not in before:
        return Line(f"{what}: изменён", _pairs(before, after), service=True)
    who = row.get("decided_by_id")
    decided = f"решил(а) {names.user(who)}" if who else ""
    return Line(f"{what}: {status}", "; ".join(filter(None, (decided, problems))))


def _wallet(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    if e.action != "insert":
        return Line("Баланс пересчитан", _pairs(before, after), service=True)
    amount = after.get("amount") or 0
    sign = "пополнен на" if amount > 0 else "уменьшен на"
    return Line(f"Баланс {sign} {aed(abs(amount))}", f"стало {aed(after.get('balance_after'))}")


def _grants(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    term = f"действуют до {row['valid_until']}" if row.get("valid_until") else "без срока"
    if e.action == "insert":
        return Line(f"Выданы бесплатные игры: {row.get('games')}", term)
    if before.get("revoked_at", "") is None:
        return Line(f"Отозваны бесплатные игры: {row.get('games')}", term)
    return Line("Изменены бесплатные игры", _pairs(before, after))


def _late(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    if e.action == "insert":
        return Line("Отказ позже срока: взнос остаётся за игроком")
    return Line("Поздний отказ больше не числится", _pairs(before, after))


def _player_price(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    if e.action == "delete":
        return Line("Скидка на игру убрана", f"была цена {aed(before.get('amount'))}")
    if "amount" in before:
        return Line("Изменена скидка на игру",
                    f"цена была {aed(before['amount'])}, стала {aed(after.get('amount'))}")
    return Line("Скидка на игру", f"цена для игрока {aed(after.get('amount'))}")


def _unpaid(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    when = "к началу игры" if e.action == "start" else "к концу игры"
    debtors = after.get("debtors") or []
    got = f"собрано {aed(after.get('received'))}"
    if not debtors:
        return Line(f"Все оплатили {when}", got)
    names = ", ".join(f"{d['name']} {aed(d['amount'])}" for d in debtors)
    return Line(f"Не оплатили {when}: {len(debtors)} из {after.get('players')}", f"{names}; {got}")


def _participants(e: JournalEvent, before: Data, after: Data, names: Names) -> Line:
    row = after or before
    by_self = e.actor_id is None or e.actor_id == row.get("user_id")
    if e.action == "insert":
        place = _PLACE.get(str(row.get("status")), str(row.get("status")))
        cash = "оплатит наличными на месте" if row.get("pays_cash") else ""
        return Line("Запись на игру" if by_self else "Игрока записал админ",
                    ", ".join(filter(None, (place, cash))))
    if e.action == "delete":
        return Line("Отказ от игры" if by_self else "Игрока убрали из игры",
                    f"был {_PLACE.get(str(row.get('status')), '')}")
    if "user_id" in before:
        return Line("Место в игре перешло другому игроку",
                    f"был {names.user(before['user_id'])}, стал {names.user(after.get('user_id'))}")
    if "status" in before:
        old, new = str(before["status"]), str(after.get("status"))
        return Line(f"Теперь {_PLACE.get(new, new)}", f"был {_PLACE.get(old, old)}")
    if "pays_cash" in before:
        return Line("Выбрал(а) оплату наличными" if after.get("pays_cash") else "Выбрал(а) оплату по ссылке")
    if after.get("attendance_confirmed_at") and "attendance_confirmed_at" in before:
        return Line("Подтвердил(а), что придёт")
    if "attendance_requested_at" in before:
        return Line("Бот попросил подтвердить участие")
    if "partner_id" in before:
        return Line("Изменён партнёр",
                    f"был {names.user(before['partner_id'])}, стал {names.user(after.get('partner_id'))}")
    return Line("Изменена запись игрока", _pairs(before, after), service=True)


_GAME_STATUS = {
    "registration": "Открыта запись на игру", "active": "Игра началась",
    "completed": "Игра завершена", "cancelled": "Игра отменена", "draft": "Игра снова черновик",
}


def _games(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    price = (row.get("format_settings") or {}).get("participation_price_aed")
    facts = ", ".join(filter(None, (
        str(row.get("date") or ""), str(row.get("start_time") or "")[:5], row.get("venue_name"),
        f"мест: {row.get('max_participants')}", f"цена {price} AED" if price else "без цены",
    )))
    if e.action == "insert":
        return Line("Создана игра", f"{_STATUS.get(str(row.get('status')), '')}, {facts}")
    if e.action == "delete":
        return Line("Игра удалена", facts)
    technical = ("community_announcement_message_id", "champion_user_ids", "entry_code")
    if "status" in before:
        new = str(after.get("status"))
        return Line(_GAME_STATUS.get(new, new), _pairs(before, after, ("status", *technical)))
    if details := _pairs(before, after, technical):
        return Line("Изменена игра", details)
    if after.get("community_announcement_message_id") and "community_announcement_message_id" in before:
        return Line("Анонс опубликован в группе")
    return Line("Служебная отметка игры", ", ".join(before), service=True)


def _matches(e: JournalEvent, before: Data, after: Data, names: Names) -> Line:
    row = after or before
    teams = " против ".join(
        " и ".join(names.user(row[k]) for k in pair if row.get(k))
        for pair in (("team1_player1_id", "team1_player2_id"), ("team2_player1_id", "team2_player2_id"))
    )
    where = f"раунд {row.get('round')}, матч {row.get('match_number')}: {teams}"
    if e.action == "insert":
        return Line("Составлен матч", where, service=True)
    if e.action == "delete":
        return Line("Удалён матч", where, service=True)
    if "score_team1" in before or "score_team2" in before:
        had = before.get("score_team1", row.get("score_team1")), before.get("score_team2", row.get("score_team2"))
        now = row.get("score_team1"), row.get("score_team2")
        was = f"; было {had[0]}:{had[1]}" if had[0] is not None else ""
        title = f"Счёт {now[0]}:{now[1]}" if now[0] is not None else "Счёт стёрт"
        return Line(title, where + was)
    return Line("Изменён матч", where, service=True)


def _rating(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    return Line(
        f"Рейтинг: {row.get('rating_before', 0):.2f} → {row.get('rating_after', 0):.2f}",
        "отменено" if e.action == "delete" else "", service=True,
    )


def _users(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    name = " ".join(filter(None, (row.get("first_name"), row.get("last_name"))))
    if e.action == "insert":
        by_hand = (row.get("telegram_id") or 0) <= 0
        nick = f"@{row['username']}" if row.get("username") else ""
        return Line("Игрок добавлен вручную" if by_hand else "Новый игрок",
                    ", ".join(filter(None, (name, nick, row.get("level")))))
    if e.action == "delete":
        return Line("Профиль удалён", name)
    return Line("Изменён профиль", _pairs(before, after, ("telegram_id",)),
                service="games_count" in before)  # after a match


def _outbox(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    row = after or before
    payload = row.get("payload") or {}
    text = _plain(payload.get("text") or payload.get("caption") or "чек игрока")
    if e.action == "update" and "status" in before and row.get("status") != "pending":
        if row.get("status") == "sent":
            return Line("Бот написал", text)
        return Line("Сообщение бота не дошло", f"{text}\n{row.get('last_error') or ''}".strip())
    if e.action == "insert":
        return Line("Сообщение бота поставлено в очередь", text, service=True)
    return Line("Попытка отправить сообщение", str(row.get("last_error") or ""), service=True)


def _bot_out(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    group = " в группе" if (after.get("chat_id") or 0) < 0 else ""
    text, error = _plain(after.get("text")), after.get("error")
    if e.action == "answer":  # a pop-up over the pressed button
        return Line("Бот ответил на кнопку", text, service=not text)
    verb = {"send": "написать", "edit": "изменить сообщение", "delete": "удалить сообщение"}
    done = {"send": "Бот написал", "edit": "Бот изменил сообщение", "delete": "Бот удалил сообщение"}
    if error:
        return Line(
            f"Бот не смог {verb.get(e.action, e.action)}{group}", f"{text}\n{error}".strip(),
            service="not modified" in str(error),
        )
    return Line(done.get(e.action, e.action) + group, text, service=e.action == "edit")


def _bot_in(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    text = str(after.get("text") or "")
    who = " ".join(filter(None, (after.get("name"), f"@{after['username']}" if after.get("username") else "")))
    note = "; ".join(filter(None, (who, f"сбой: {after['error']}" if after.get("error") else "")))
    if e.action == "button":
        return Line(f"Кнопка в боте: {after.get('label') or text}", note)
    if e.action == "file":
        return Line("Прислал(а) файл боту", note)
    if e.action == "member":
        return Line(f"Бот в группе: {text}", note)
    return Line(f"Написал(а) боту: {text}", note)


_REQUESTS: tuple[tuple[str, str], ...] = (
    (r"/internal/web-login/answer", "Вход в бухгалтерию"),
    (r"/accounting/auth/logout", "Выход из бухгалтерии"),
    (r"/internal/join-from-callback|/tournaments/.+/join|/tournaments/join.*", "Записаться на игру"),
    (r"/internal/leave-from-callback|/tournaments/.+/leave", "Отказаться от игры"),
    (r"/internal/confirm-attendance|/tournaments/.+/(confirm|attendance).*", "Подтвердить участие"),
    (r"/internal/receipts/paid", "«Я оплатил(а)»"),
    (r"/internal/receipts/cash", "Выбрать наличные"),
    (r"/internal/receipts/decide", "Решение по чеку"),
    (r"/internal/receipts.*", "Прислать чек"),
    (r"/payments/webhook.*", "Сообщение от Ziina"),
    (r"/payments/.+", "Оплата в приложении"),
    (r"/accounting/tournaments/.+/fees/.+", "Отметить взнос"),
    (r"/accounting/tournaments/.+/price", "Скидка игроку"),
    (r"/accounting/balances/.+", "Изменить баланс"),
    (r"/accounting/free-games/.+", "Бесплатные игры"),
    (r"/accounting/entries.*", "Запись в бухгалтерии"),
    (r"/tournaments/?|/accounting/games", "Создать игру"),
    (r"/tournaments/\d+|/tournaments/.+/setup", "Изменить игру"),
    (r"/tournaments/.+/open|/accounting/games/.+/open", "Открыть запись"),
    (r"/tournaments/.+/announce", "Опубликовать в группу"),
    (r"/tournaments/.+/participants/manual", "Добавить игрока"),
    (r"/tournaments/.+/replace", "Заменить игрока"),
    (r"/tournaments/.+/start", "Запустить игру"),
    (r"/tournaments/.+/score", "Внести счёт"),
    (r"/tournaments/.+/cancel", "Отменить игру"),
    (r"/tournaments/.+/kick", "Убрать игрока"),
    (r"assistant", "Команда ИИ-ассистента"),
)


def _request(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    path = str(after.get("path") or "")
    what = next((name for pattern, name in _REQUESTS if re.fullmatch(pattern, path)), None)
    refusal = str(after.get("refusal") or "")
    what = what or f"{after.get('method', '')} {path}".strip()
    if e.action >= "500":
        return Line(f"Ошибка сервера: {what}", refusal)
    if e.action >= "400":
        return Line(f"Не вышло: {what}", refusal)
    if what in ("Вход в бухгалтерию", "Выход из бухгалтерии"):
        return Line(f"{what}: отказано" if refusal else what, refusal)
    return Line(f"Запрос: {what}", service=True)


def _export(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    return Line("Выгружен журнал")


def _site_text(e: JournalEvent, before: Data, after: Data, _: Names) -> Line:
    if (after or before).get("key") == "holiday_theme":
        who = {"me": "видит только владелец", "all": "видят все"}.get(after.get("body"), "выключена")
        return Line("Праздничная тема", who)
    return Line(f"Правила клуба: {_ACTIONS.get(e.action, e.action)}", _pairs(before, after))


def _hidden(title: str) -> Callable[[JournalEvent, Data, Data, Names], Line]:
    return lambda e, before, after, _: Line(title, _pairs(before, after), service=True)


_DESCRIBE: dict[str, Callable[[JournalEvent, Data, Data, Names], Line]] = {
    "accounting_entries": _entries,
    "accounting_changes": _hidden("История исправлений"),  # the entry itself tells more
    "accounting_books": _books,
    "payments": _payments,
    "payment_receipts": _receipts,
    "wallet_transactions": _wallet,
    "user_wallets": _hidden("Кошелёк игрока"),
    "free_game_grants": _grants,
    "late_leaves": _late,
    "player_prices": _player_price,
    "unpaid": _unpaid,
    "tournament_participants": _participants,
    "tournaments": _games,
    "tournament_matches": _matches,
    "rating_changes": _rating,
    "announcement_images": _hidden("Картинка анонса"),
    "users": _users,
    "site_texts": _site_text,
    "notifications": _hidden("Уведомление в приложении"),
    "outbox": _outbox,
    "bot_in": _bot_in,
    "bot_out": _bot_out,
    "request": _request,
    "export": _export,
}
_OTHER = {
    "courts": "Корт", "bookings": "Бронь корта",
    "booking_players": "Игрок в брони", "assistant_connections": "Доступ ИИ-ассистента",
}
_ACTIONS = {"insert": "добавлено", "update": "изменено", "delete": "удалено"}


def describe(e: JournalEvent, names: Names) -> Line:
    before, after = e.before or {}, e.after or {}
    if e.action == "snapshot":
        return Line("Как было, когда журнал начался", e.subject, service=True)
    if handler := _DESCRIBE.get(e.subject):
        return handler(e, before, after, names)
    return Line(f"{_OTHER.get(e.subject, e.subject)}: {_ACTIONS.get(e.action, e.action)}",
                _pairs(before, after))
