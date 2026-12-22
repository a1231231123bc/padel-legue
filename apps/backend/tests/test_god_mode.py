"""God mode: an admin plays as a regular player until they switch it on."""
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.dependencies import (
    require_admin,
    require_organizer_or_admin,
    require_tournament_creator,
)
from app.domains.accounting.auth import is_admin
from app.routers.users import get_me, update_me
from app.schemas.user import UserUpdate

GUARDS = (require_admin, require_organizer_or_admin, require_tournament_creator)


@pytest.mark.asyncio
async def test_admin_switches_god_mode_off_and_on(db, make_user):
    admin = await make_user(role="admin")
    me = await get_me(admin, db)
    assert (me.role.value, me.can_god_mode, me.god_mode) == ("admin", True, True)

    me = await update_me(UserUpdate(god_mode=False), admin, db)
    assert (me.role.value, me.can_god_mode, me.god_mode) == ("user", True, False)
    for guard in GUARDS:
        with pytest.raises(HTTPException) as exc:
            await guard(admin)
        assert exc.value.status_code == 403

    # The rights themselves stay: web accounting, the assistant, the club's group.
    assert admin.role == "admin"
    assert is_admin(admin)
    assert admin.can_link_community_chat

    me = await update_me(UserUpdate(god_mode=True), admin, db)
    assert me.role.value == "admin"
    for guard in GUARDS:
        assert await guard(admin) is admin


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["user", "organizer"])
async def test_only_admins_have_the_switch(db, make_user, role):
    user = await make_user(role=role)
    me = await get_me(user, db)
    assert (me.role.value, me.can_god_mode, me.god_mode) == (role, False, False)
    with pytest.raises(HTTPException) as exc:
        await update_me(UserUpdate(god_mode=True), user, db)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_other_profile_edits_leave_god_mode_alone(db, make_user):
    admin = await make_user(role="admin", god_mode=False)
    me = await update_me(UserUpdate(first_name="Pavel"), admin, db)
    assert me.god_mode is False
    with pytest.raises(ValidationError):
        UserUpdate(god_mode=None)
