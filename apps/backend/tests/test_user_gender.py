"""Gender is set once by the player; an admin can correct it."""
import pytest
from fastapi import HTTPException

from app.routers.admin import set_user_gender
from app.schemas.user import AdminUserGenderRequest, UserUpdate
from app.services.user import UserService


@pytest.mark.asyncio
async def test_player_sets_gender_once(db, make_user):
    user = await make_user()
    service = UserService(db)

    out = await service.update(user.id, UserUpdate(gender="female"))
    assert out.gender == "female"

    # Same value again is harmless, other fields still editable.
    out = await service.update(user.id, UserUpdate(gender="female", level="D"))
    assert out.level == "D"

    with pytest.raises(HTTPException) as exc:
        await service.update(user.id, UserUpdate(gender="male"))
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_can_fix_gender(db, make_user):
    admin = await make_user(role="admin")
    user = await make_user(gender="female")

    out = await set_user_gender(user.id, AdminUserGenderRequest(gender="male"), db, admin)
    assert out.gender == "male"

    out = await set_user_gender(user.id, AdminUserGenderRequest(gender=None), db, admin)
    assert out.gender is None
