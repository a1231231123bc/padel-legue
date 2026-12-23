"""Browser login confirmed in the Telegram bot.

1. The site asks for a login: the browser gets a random secret in an HttpOnly
   cookie, a link to the bot and a two-digit number to show on the screen.
2. The bot asks which number is on the screen and passes the answer here.
   Picking the number (instead of a plain "yes") protects an admin who was
   sent somebody else's login link.
3. The browser polls; once an admin has confirmed, its cookie is the session.

Inside the Mini App no login is needed: Telegram initData is enough.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.domains.accounting.models import WebSession
from app.domains.journal.origin import current_origin, set_actor
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.routers.internal import _verify_bot_secret
from app.schemas.user import UserCreate

COOKIE = "accounting_session"
LOGIN_TTL = timedelta(minutes=10)
SESSION_TTL = timedelta(days=30)
MAX_PENDING = 100  # unfinished logins at a time, against flooding

_ADMIN_ROLES = {UserRole.admin.value, UserRole.superadmin.value}

router = APIRouter()
bot_router = APIRouter()


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def is_admin(user: User) -> bool:
    return user.is_active and (
        user.role in _ADMIN_ROLES or user.telegram_id in settings.admin_telegram_ids_set
    )


async def accounting_user(
    x_init_data: str | None = Header(None, alias="X-Init-Data"),
    accounting_session: str | None = Cookie(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Admin from the browser session or, inside Telegram, from initData."""
    if x_init_data:
        user: User | None = await get_current_user(x_init_data, db)
    else:
        user = None
        if accounting_session:
            row = await db.scalar(
                select(WebSession).where(
                    WebSession.browser_hash == _hash(accounting_session),
                    WebSession.status == "approved",
                    WebSession.expires_at > datetime.now(UTC),
                )
            )
            if row and row.user_id:
                user = await db.get(User, row.user_id)
        if user is None:
            raise HTTPException(status_code=401, detail="Войдите через Telegram")
    if not is_admin(user):
        raise HTTPException(status_code=403, detail="Бухгалтерия доступна только администраторам")
    await set_actor(db, user)
    return user


class LoginStart(BaseModel):
    url: str
    code: str
    expires_in: int


@router.post("/start", response_model=LoginStart)
async def start_login(response: Response, db: AsyncSession = Depends(get_db)) -> LoginStart:
    now = datetime.now(UTC)
    await db.execute(delete(WebSession).where(WebSession.expires_at < now))
    pending = await db.scalar(
        select(func.count()).select_from(WebSession).where(WebSession.status == "pending")
    )
    if (pending or 0) >= MAX_PENDING:
        raise HTTPException(status_code=429, detail="Слишком много попыток, попробуйте позже")
    browser, link = secrets.token_urlsafe(32), secrets.token_urlsafe(18)
    code = str(secrets.randbelow(90) + 10)
    db.add(
        WebSession(
            browser_hash=_hash(browser),
            link_hash=_hash(link),
            code=code,
            status="pending",
            expires_at=now + LOGIN_TTL,
        )
    )
    response.set_cookie(
        COOKIE,
        browser,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=settings.environment.strip().lower() != "development",
        samesite="lax",
        path="/api/v1/accounting",
    )
    bot = settings.telegram_bot_username.lstrip("@").strip()
    return LoginStart(
        url=f"https://t.me/{bot}?start=login_{link}",
        code=code,
        expires_in=int(LOGIN_TTL.total_seconds()),
    )


@router.get("/status")
async def login_status(
    accounting_session: str | None = Cookie(None), db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    """pending / approved / denied / expired — for the waiting browser."""
    row = (
        await db.scalar(
            select(WebSession).where(WebSession.browser_hash == _hash(accounting_session))
        )
        if accounting_session
        else None
    )
    if row is None or row.expires_at <= datetime.now(UTC):
        return {"status": "expired"}
    return {"status": row.status}


@router.post("/logout")
async def logout(
    response: Response,
    accounting_session: str | None = Cookie(None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:
    if accounting_session:
        await db.execute(
            delete(WebSession).where(WebSession.browser_hash == _hash(accounting_session))
        )
    response.delete_cookie(COOKIE, path="/api/v1/accounting")
    return {"ok": True}


# ── Called by the bot ────────────────────────────────────────────────────────


class LoginLink(BaseModel):
    token: str


class LoginAnswer(LoginLink):
    code: str
    telegram_id: int
    first_name: str = ""
    last_name: str | None = None
    username: str | None = None


def _journal_refusal(reason: str) -> None:
    if origin := current_origin.get():
        origin.refusal = reason


async def _pending(db: AsyncSession, token: str) -> WebSession:
    row = await db.scalar(
        select(WebSession).where(WebSession.link_hash == _hash(token)).with_for_update()
    )
    if row is None or row.status != "pending" or row.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=404, detail="Login link expired")
    return row


@bot_router.post("/web-login/options")
async def login_options(
    body: LoginLink, _: None = Depends(_verify_bot_secret), db: AsyncSession = Depends(get_db)
) -> dict[str, list[str]]:
    """Three numbers for the bot buttons; the right one is on the site."""
    row = await _pending(db, body.token)
    options = {row.code}
    while len(options) < 3:
        options.add(str(secrets.randbelow(90) + 10))
    return {"options": sorted(options)}


@bot_router.post("/web-login/answer")
async def login_answer(
    body: LoginAnswer, _: None = Depends(_verify_bot_secret), db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    row = await _pending(db, body.token)
    if body.code != row.code:  # one try only: "not me" or a wrong number
        row.status = "denied"
        _journal_refusal("Нажали не то число или «Это не я»")
        return {"status": "denied"}
    repo = UserRepository(db)
    user = await repo.get_by_telegram_id(body.telegram_id)
    if user is None and body.telegram_id in settings.admin_telegram_ids_set:
        user, _created = await repo.upsert(
            UserCreate(
                telegram_id=body.telegram_id,
                username=body.username,
                first_name=body.first_name or "Admin",
                last_name=body.last_name,
            )
        )
    if user is None or not is_admin(user):
        row.status = "denied"
        _journal_refusal("Не администратор")
        return {"status": "forbidden"}
    if user.role not in _ADMIN_ROLES:
        user.role = UserRole.admin.value
    row.user_id = user.id
    row.status = "approved"
    row.expires_at = datetime.now(UTC) + SESSION_TTL
    return {"status": "approved"}
