"""Server-side texts in Russian or English.

The Russian text is the key; English lives in ``app/i18n_en.py``. A missing
English line falls back to Russian, so a message is never empty.

    tr("Турнир не найден")                       # language of the current request
    tr("Вы записались на {title}", "en", title=t.title)
    Msg("Вы записались на {title}", title=t.title).render(user.language)

``Msg`` is for texts that go to several people (notifications, group posts):
each recipient gets it in their own language.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal

from app.i18n_en import EN

Lang = Literal["ru", "en"]
DEFAULT_LANG: Lang = "ru"

# Russian-speaking Telegram clients get Russian, everyone else English
# (same rule as the Mini App, src/i18n/index.ts).
_RU_LIKE = {"ru", "uk", "be", "kk", "uz", "ky", "tg", "hy", "az", "ka"}

current_lang: ContextVar[Lang] = ContextVar("current_lang", default=DEFAULT_LANG)


def normalize_lang(code: str | None) -> Lang | None:
    """'en-US' → 'en', 'uk' → 'ru', '' / None → None."""
    if not code:
        return None
    short = code.strip().lower()[:2]
    if short in ("ru", "en"):
        return short  # type: ignore[return-value]
    return "ru" if short in _RU_LIKE else "en"


def resolve_lang(lang: str | None = None) -> Lang:
    """``lang`` if given, else the current request's language."""
    return normalize_lang(lang) or current_lang.get()


def lang_of(user: object | None) -> Lang:
    """A user's language: their saved choice, else Russian."""
    return normalize_lang(getattr(user, "language", None)) or DEFAULT_LANG


def use_user_language(user: object | None) -> None:
    """Answer this request in the user's saved language, if they have one."""
    lang = normalize_lang(getattr(user, "language", None))
    if lang:
        current_lang.set(lang)


def tr(ru: str, lang: str | None = None, /, **values: object) -> str:
    """Translate ``ru`` into ``lang`` (default: the current request's language)."""
    target = resolve_lang(lang)
    text = EN.get(ru, ru) if target == "en" else ru
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


@dataclass(frozen=True)
class Msg:
    """A text rendered later, once the reader's language is known."""

    key: str
    values: dict[str, object] = field(default_factory=dict)

    def __init__(self, key: str, /, **values: object) -> None:
        object.__setattr__(self, "key", key)
        object.__setattr__(self, "values", values)

    def render(self, lang: str | None) -> str:
        values = {k: render(v, lang) if isinstance(v, Msg) else v for k, v in self.values.items()}
        return tr(self.key, lang or DEFAULT_LANG, **values)


Text = str | Msg


def render(text: Text | None, lang: str | None) -> str | None:
    """Render a plain string (returned as is) or a ``Msg``."""
    if text is None or isinstance(text, str):
        return text
    return text.render(lang)


def join_lines(lang: str | None, *parts: Text | None, sep: str = "\n") -> str:
    """Render and join the non-empty parts."""
    return sep.join(p for p in (render(x, lang) for x in parts) if p)
