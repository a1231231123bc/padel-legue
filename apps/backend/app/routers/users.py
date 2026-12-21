from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User, UserLevel
from app.schemas.user import RatingBoard, UserOut, UserUpdate
from app.services.rating_board import get_rating_board
from app.services.user import UserService

router = APIRouter()


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> None:
    """Close the caller's account: personal data is erased, shared history
    (matches, tournaments, payments) stays under an anonymous name."""
    service = UserService(session)
    try:
        await service.delete(current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    await session.commit()


@router.get("/me", response_model=UserOut)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserOut:
    return UserOut.model_validate(current_user)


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
    level: UserLevel | None = Query(default=None, description="Only players of this level"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> RatingBoard:
    """Global player rating (1.0–7.0), best first, plus the caller's own place."""
    return await get_rating_board(
        session,
        me=current_user,
        level=level.value if level else None,
        limit=limit,
        offset=offset,
    )
