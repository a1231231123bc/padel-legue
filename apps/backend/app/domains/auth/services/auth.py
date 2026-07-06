"""Auth orchestration: provider login → User + AuthIdentity → JWT pair."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.models.identity import AuthIdentity, AuthProvider, DeviceToken
from app.domains.auth.services import tokens
from app.domains.auth.services.providers import (
    ProviderIdentity,
    get_provider,
)
from app.models.user import User

# Providers whose uid is a Telegram id — bridge to the legacy users.telegram_id
# so existing accounts aren't duplicated during the transition.
_TELEGRAM_LIKE = {AuthProvider.dev.value, AuthProvider.telegram.value}


async def _find_by_identity(db: AsyncSession, provider: str, uid: str) -> User | None:
    row = (await db.execute(
        select(User)
        .join(AuthIdentity, AuthIdentity.user_id == User.id)
        .where(AuthIdentity.provider == provider, AuthIdentity.provider_uid == uid)
    )).scalar_one_or_none()
    return row


async def _resolve_user(db: AsyncSession, ident: ProviderIdentity) -> User:
    user = await _find_by_identity(db, ident.provider, ident.uid)
    if user is not None:
        return user

    # Bridge telegram-like logins to an existing legacy user by telegram_id.
    if ident.provider in _TELEGRAM_LIKE and ident.uid.isdigit():
        tg_id = int(ident.uid)
        user = (await db.execute(
            select(User).where(User.telegram_id == tg_id)
        )).scalar_one_or_none()
        if user is None:
            user = User(telegram_id=tg_id, first_name=ident.first_name or "User")
            db.add(user)
            await db.flush()
    else:
        # OAuth user with no Telegram identity (telegram_id nullable since 0029).
        user = User(
            telegram_id=None,
            first_name=ident.first_name or "User",
            last_name=ident.last_name,
            username=ident.username,
            photo_url=ident.photo_url,
        )
        db.add(user)
        await db.flush()

    db.add(AuthIdentity(user_id=user.id, provider=ident.provider, provider_uid=ident.uid))
    await db.flush()
    return user


async def login(db: AsyncSession, provider_name: str, credential: str) -> tuple[User, dict]:
    provider = get_provider(provider_name)
    ident = await provider.verify(credential)
    user = await _resolve_user(db, ident)
    return user, tokens.issue_pair(user.id)


async def login_phone(db: AsyncSession, phone: str) -> tuple[User, dict]:
    """Resolve (or create) a user for an already-verified ``phone`` and issue a
    JWT pair. Reuses shared identity resolution so a phone account behaves like
    any other login method."""
    ident = ProviderIdentity(provider=AuthProvider.phone.value, uid=phone)
    user = await _resolve_user(db, ident)
    if user.phone != phone:
        user.phone = phone
        await db.flush()
    return user, tokens.issue_pair(user.id)


async def refresh(refresh_token: str) -> dict:
    user_id = tokens.decode(refresh_token, expected_type="refresh")
    return {"access_token": tokens.issue_access(user_id), "token_type": "bearer"}


async def link_identity(
    db: AsyncSession, user_id: int, provider_name: str, credential: str
) -> AuthIdentity:
    provider = get_provider(provider_name)
    ident = await provider.verify(credential)
    existing = await _find_by_identity(db, ident.provider, ident.uid)
    if existing is not None and existing.id != user_id:
        raise ValueError("This identity is already linked to another account")
    row = AuthIdentity(user_id=user_id, provider=ident.provider, provider_uid=ident.uid)
    db.add(row)
    await db.flush()
    return row


async def register_device(
    db: AsyncSession, user_id: int, platform: str, token: str, push_provider: str = "webpush"
) -> DeviceToken:
    existing = (await db.execute(
        select(DeviceToken).where(DeviceToken.token == token)
    )).scalar_one_or_none()
    if existing is not None:
        existing.user_id = user_id
        existing.platform = platform
        existing.push_provider = push_provider
        await db.flush()
        return existing
    row = DeviceToken(
        user_id=user_id, platform=platform, token=token, push_provider=push_provider
    )
    db.add(row)
    await db.flush()
    return row
