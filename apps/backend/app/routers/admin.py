from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_admin
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.court import AdminCourtCreateRequest, CourtCreate, CourtOut
from app.schemas.user import AdminUserGrantRequest, UserCreate, UserOut
from app.services.court import CourtService

router = APIRouter()


@router.post("/users/grant", response_model=UserOut)
async def grant_user_access(
    payload: AdminUserGrantRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> UserOut:
    repo = UserRepository(db)
    target = await repo.get_by_telegram_id(payload.telegram_id)
    if not target:
        target = await repo.create(
            UserCreate(
                telegram_id=payload.telegram_id,
                first_name=f"User {payload.telegram_id}",
            )
        )

    if payload.role == UserRole.superadmin and current_user.role != UserRole.superadmin.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only superadmin can assign superadmin")

    target.role = payload.role.value
    if payload.role in {UserRole.admin, UserRole.superadmin}:
        target.organizer_approved = True
    elif payload.role == UserRole.organizer:
        target.organizer_approved = payload.organizer_approved
    else:
        target.organizer_approved = False

    await db.flush()
    return UserOut.model_validate(target)


@router.post("/courts", response_model=CourtOut, status_code=status.HTTP_201_CREATED)
async def create_court(
    payload: AdminCourtCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_admin),
) -> CourtOut:
    service = CourtService(db)
    return await service.create_court(
        CourtCreate(
            name=payload.name.strip(),
            maps_url=str(payload.maps_url),
            price_per_hour=1,
        )
    )
