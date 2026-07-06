"""Auth HTTP API. Mounted at /api/v1/auth.

Groundwork complete; OAuth providers stubbed. ``/login`` with provider ``dev``
issues a real JWT today, so the app already runs on session tokens. Wiring
Apple/Google/VK later = implementing their ``verify()`` — this router is done.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.domains.auth.schemas.auth import (
    AuthUser,
    DeviceRegister,
    LinkRequest,
    LoginRequest,
    LoginResponse,
    PhoneRequestIn,
    PhoneRequestOut,
    PhoneVerifyIn,
    ProfileUpdateIn,
    RefreshRequest,
    TokenPair,
)
from app.domains.auth.services import auth as auth_svc
from app.domains.auth.services import otp as otp_svc
from app.domains.auth.services.otp import OtpError
from app.domains.auth.services.providers import (
    ProviderAuthError,
    ProviderNotConfigured,
    available_providers,
)
from app.models.user import User

router = APIRouter()


@router.get("/providers")
async def providers() -> dict[str, bool]:
    """Which login methods are wired — the client renders buttons accordingly."""
    return available_providers()


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    if body.provider == "dev" and settings.environment != "development":
        raise HTTPException(status_code=403, detail="Dev login disabled outside development")
    try:
        user, pair = await auth_svc.login(db, body.provider, body.credential)
    except ProviderNotConfigured as e:
        raise HTTPException(status_code=501, detail=str(e))
    except ProviderAuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    return LoginResponse(tokens=TokenPair(**pair), user=AuthUser.model_validate(user))


@router.post("/phone/request", response_model=PhoneRequestOut)
async def phone_request(
    body: PhoneRequestIn, db: AsyncSession = Depends(get_db)
) -> PhoneRequestOut:
    """Send an SMS login code to a phone. Rate-limited per number."""
    try:
        phone, result = await otp_svc.request_code(db, body.phone)
    except OtpError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return PhoneRequestOut(
        phone=phone,
        expires_in=result.expires_in,
        resend_in=result.resend_in,
        dev_code=result.dev_code,
    )


@router.post("/phone/verify", response_model=LoginResponse)
async def phone_verify(
    body: PhoneVerifyIn, db: AsyncSession = Depends(get_db)
) -> LoginResponse:
    """Verify an SMS code → issue a JWT session (creating the account if new)."""
    try:
        phone = await otp_svc.verify_code(db, body.phone, body.code)
    except OtpError as e:
        raise HTTPException(status_code=400, detail=str(e))
    user, pair = await auth_svc.login_phone(db, phone)
    return LoginResponse(tokens=TokenPair(**pair), user=AuthUser.model_validate(user))


@router.patch("/profile", response_model=AuthUser)
async def update_profile(
    body: ProfileUpdateIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Update the basic onboarding profile (name, city, photo, level)."""
    data = body.model_dump(exclude_unset=True)
    if "first_name" in data and data["first_name"] is not None:
        current_user.first_name = data["first_name"].strip() or current_user.first_name
    if "last_name" in data:
        current_user.last_name = data["last_name"]
    if "city" in data and data["city"] is not None:
        current_user.city = data["city"].strip() or None
    if "photo_url" in data:
        current_user.photo_url = data["photo_url"]
    if "level" in data and data["level"]:
        current_user.level = data["level"].strip().upper()
    await db.flush()
    return current_user


@router.post("/refresh", response_model=TokenPair)
async def refresh(body: RefreshRequest) -> TokenPair:
    from app.domains.auth.services.tokens import TokenError
    try:
        return TokenPair(**await auth_svc.refresh(body.refresh_token))
    except TokenError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/me", response_model=AuthUser)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.post("/link", status_code=201)
async def link(
    body: LinkRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        row = await auth_svc.link_identity(db, current_user.id, body.provider, body.credential)
    except ProviderNotConfigured as e:
        raise HTTPException(status_code=501, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"status": "linked", "identity_id": row.id, "provider": row.provider}


@router.post("/devices", status_code=201)
async def register_device(
    body: DeviceRegister,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await auth_svc.register_device(
        db, current_user.id, body.platform, body.token, body.push_provider
    )
    return {"status": "registered", "device_id": row.id}
