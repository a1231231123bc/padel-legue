import hashlib
import hmac
import json
from collections.abc import Callable
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate


def _verify_telegram_init_data(init_data: str) -> dict:
    """
    Verify Telegram WebApp initData hash.
    Returns parsed user dict if valid.
    """
    # parse_qsl already performs URL-decoding; double decoding breaks Telegram hash validation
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

    user_json = params.get("user", "{}")
    return json.loads(user_json)


async def get_current_user(
    x_init_data: str | None = Header(None, alias="X-Init-Data"),
    session: AsyncSession = Depends(get_db),
) -> User:
    """
    Extract and verify Telegram user from X-Init-Data header.
    Auto-creates user on first visit.
    """
    if not x_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Telegram initData. Open app from Telegram bot.",
        )

    # In development mode, allow bypass with a test header
    if settings.environment == "development" and x_init_data.startswith("dev:"):
        tg_id = int(x_init_data.split(":")[1])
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
