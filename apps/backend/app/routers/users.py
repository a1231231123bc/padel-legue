from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.domains.payments.services.wallet import get_balance
from app.i18n import tr
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import RatingBoard, UserOut, UserUpdate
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
    session.expunge(current_user)
    service = UserService(session)
    await service.delete(user_id)
    await session.commit()


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserOut:
    out = UserOut.model_validate(current_user)
    if current_user.can_link_community_chat:
        # With one chat for the club, everybody who runs games sees it as linked.
        chat = await UserRepository(session).community_chat(current_user)
        out.community_chat_id = chat[0] if chat else None
    return out


@router.patch("/me", response_model=UserOut)
async def update_me(
    data: UserUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> UserOut:
    service = UserService(session)
    return await service.update(current_user.id, data)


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
