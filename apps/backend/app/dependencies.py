import hashlib
import hmac
import json
import logging
import time
from collections.abc import Callable
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate

logger = logging.getLogger(__name__)

MAX_INIT_DATA_AGE_SECONDS = 86400  # 24 hours (Telegram sessions are long-lived)


def _dev_auth_allowed() -> bool:
    """Dev-mode bypass allowed only when explicitly running in non-production env.
    Hard fail-safe: any environment other than the literal 'development' string disables it.
    """
    return settings.environment.strip().lower() == "development"


def _verify_telegram_init_data(init_data: str) -> dict:
    """
    Verify Telegram WebApp initData hash and auth_date freshness.
    Returns parsed user dict if valid.
    """
    params = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = params.pop("hash", None)
    if not received_hash:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing hash")

    data_check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(params.items())
    )
    secret_key = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid initData")

    # Replay protection: reject stale initData
    auth_date_str = params.get("auth_date", "")
    if auth_date_str:
        try:
            auth_date = int(auth_date_str)
            if time.time() - auth_date > MAX_INIT_DATA_AGE_SECONDS:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="initData expired, please reopen the app",
                )
        except ValueError:
            pass

    user_json = params.get("user", "{}")
    return json.loads(user_json)


async def _user_from_bearer(session: AsyncSession, authorization: str) -> User:
    """Resolve a user from our own ``Authorization: Bearer <access-jwt>``."""
    from app.domains.auth.services.tokens import TokenError, decode

    token = authorization.split(" ", 1)[1].strip()
    try:
        user_id = decode(token, expected_type="access")
    except TokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is disabled")
    return user


async def get_current_user(
    x_init_data: str | None = Header(None, alias="X-Init-Data"),
    authorization: str | None = Header(None),
    session: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the current user.

    Precedence: our own JWT session (``Authorization: Bearer …``) → Telegram
    ``X-Init-Data`` (legacy / dev). The Bearer path is what the PWA/native app
    uses after ``/auth/login``; the initData path keeps the Telegram Mini App
    working during the transition.
    """
    if authorization and authorization.lower().startswith("bearer "):
        return await _user_from_bearer(session, authorization)

    if not x_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing credentials. Sign in via /auth/login or open from Telegram.",
        )

    # In development mode only, allow bypass with a test header.
    # Hard guard: refuse the dev shortcut in any non-development env, even if the
    # caller sends a `dev:` prefixed header.
    if x_init_data.startswith("dev:"):
        if not _dev_auth_allowed():
            logger.warning(
                "Rejected dev auth header in environment=%r", settings.environment
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Dev auth disabled in this environment",
            )
        try:
            tg_id = int(x_init_data.split(":")[1])
        except (ValueError, IndexError):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid dev header")
        repo = UserRepository(session)
        user = await repo.get_by_telegram_id(tg_id)
        if not user:
            user, _ = await repo.upsert(
                UserCreate(telegram_id=tg_id, first_name="Dev User")
            )
        return user

    tg_user = _verify_telegram_init_data(x_init_data)
    repo = UserRepository(session)
    user, _ = await repo.upsert(
        UserCreate(
            telegram_id=tg_user["id"],
            username=tg_user.get("username"),
            first_name=tg_user.get("first_name", ""),
            last_name=tg_user.get("last_name"),
            photo_url=tg_user.get("photo_url"),
        )
    )
    if user.telegram_id in settings.admin_telegram_ids_set and user.role not in {
        UserRole.admin.value,
        UserRole.superadmin.value,
    }:
        user.role = UserRole.admin.value
        await session.flush()
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is disabled")
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    allowed_roles = {role.value for role in roles}

    async def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return current_user

    return _checker


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in {UserRole.admin.value, UserRole.superadmin.value}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return current_user


async def require_organizer_or_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in {
        UserRole.organizer.value,
        UserRole.admin.value,
        UserRole.superadmin.value,
    }:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organizer access required")
    return current_user


async def require_tournament_creator(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role in {UserRole.admin.value, UserRole.superadmin.value}:
        return current_user
    if current_user.role == UserRole.organizer.value and current_user.organizer_approved:
        return current_user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only approved organizers can create tournaments",
    )
