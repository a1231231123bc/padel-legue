"""God mode: an admin plays as a regular player until they switch it on."""
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.config import settings
from app.dependencies import (
    require_admin,
    require_organizer_or_admin,
    require_tournament_creator,
)
from app.domains.accounting.auth import is_admin
from app.routers.users import get_me, update_me
from app.schemas.user import UserUpdate

GUARDS = (require_admin, require_organizer_or_admin, require_tournament_creator)
OWNER_TG = 777


@pytest.fixture(autouse=True)
def _switch_owner(monkeypatch):
    monkeypatch.setattr(settings, "god_mode_telegram_ids", str(OWNER_TG))


@pytest.mark.asyncio
async def test_admin_switches_god_mode_off_and_on(db, make_user):
    admin = await make_user(role="admin", telegram_id=OWNER_TG)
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
async def test_role_is_needed_for_the_switch(db, make_user, role):
    user = await make_user(role=role, telegram_id=OWNER_TG)
    me = await get_me(user, db)
    assert (me.role.value, me.can_god_mode, me.god_mode) == (role, False, False)
    with pytest.raises(HTTPException) as exc:
        await update_me(UserUpdate(god_mode=True), user, db)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_other_profile_edits_leave_god_mode_alone(db, make_user):
    admin = await make_user(role="admin", god_mode=False, telegram_id=OWNER_TG)
    me = await update_me(UserUpdate(first_name="Pavel"), admin, db)
    assert me.god_mode is False
    with pytest.raises(ValidationError):
        UserUpdate(god_mode=None)


@pytest.mark.asyncio
@pytest.mark.parametrize("god_mode", [True, False])
async def test_admin_without_the_switch_is_always_admin(db, make_user, god_mode):
    admin = await make_user(role="admin", god_mode=god_mode)
    me = await get_me(admin, db)
    assert (me.role.value, me.can_god_mode, me.god_mode) == ("admin", False, False)
    for guard in GUARDS:
        assert await guard(admin) is admin
    with pytest.raises(HTTPException) as exc:
        await update_me(UserUpdate(god_mode=False), admin, db)
    assert exc.value.status_code == 403
