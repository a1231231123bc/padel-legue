from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_admin
from app.models.user import User, UserRole
from app.repositories.user import UserRepository
from app.schemas.user import AdminUserGrantRequest, UserCreate, UserOut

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
