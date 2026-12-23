from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.domains.accounting.service import deletion_blocker
from app.domains.payments.services.wallet import get_balance
from app.i18n import tr
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import MeOut, RatingBoard, ThemeUpdate, UserUpdate
from app.services.holiday_theme import can_switch_theme, get_theme_scope, set_theme_scope
from app.services.rating_board import get_rating_board
from app.services.user import UserService

router = APIRouter()


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> None:
    """Delete current user and all associated data from the application."""
    user_id = current_user.id
    if await get_balance(session, user_id) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=tr("У вас есть деньги на балансе. Сначала заберите их у организатора."),
        )
    if reason := await deletion_blocker(session, user_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=tr(reason))
    # The checks loaded the user's sign-ups too; the raw deletes must not meet them.
    session.expunge_all()
    service = UserService(session)
    await service.delete(user_id)
    await session.commit()


async def _me_out(user: User, session: AsyncSession) -> MeOut:
    out = MeOut.model_validate(user)
    out.role = UserRole(user.acting_role)
    out.god_mode = user.can_god_mode and user.god_mode
    scope = await get_theme_scope(session)
    switches_theme = can_switch_theme(user)
    out.holiday_theme = scope == "all" or (scope == "me" and switches_theme)
    out.theme_scope = scope if switches_theme else None
    if user.can_link_community_chat:
        # With one chat for the club, everybody who runs games sees it as linked.
        chat = await UserRepository(session).community_chat(user)
        out.community_chat_id = chat[0] if chat else None
    return out


@router.get("/me", response_model=MeOut)
async def get_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MeOut:
    return await _me_out(current_user, session)


@router.patch("/me", response_model=MeOut)
async def update_me(
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MeOut:
    service = UserService(session)
    await service.update(current_user.id, data)
    return await _me_out(await service.get_by_id(current_user.id), session)


@router.put("/me/theme", response_model=MeOut)
async def switch_theme(
    data: ThemeUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MeOut:
    """Who sees the holiday theme: nobody, only the caller, or all players."""
    if not can_switch_theme(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr("Тему переключает только владелец приложения."))
    await set_theme_scope(session, data.scope)
    await session.commit()
    return await _me_out(current_user, session)


@router.get("/rating", response_model=RatingBoard)
async def get_rating(
    level: str | None = Query(
        default=None,
        pattern=r"^(D-|D|D\+|C-|C|C\+|B)$",
        description="Only players whose rating is in this level band",
    ),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> RatingBoard:
    """Global player rating (1.0–7.0), best first, plus the caller's own place."""
    return await get_rating_board(
        session,
        me=current_user,
        level=level,
        limit=limit,
        offset=offset,
    )
