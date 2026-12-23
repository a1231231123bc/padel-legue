"""The holiday theme: one person picks who sees it, nobody else can."""
import pytest
from fastapi import HTTPException

from app.config import settings
from app.domains.journal.describe import Names, describe
from app.domains.journal.models import JournalEvent
from app.routers.users import get_me, switch_theme
from app.schemas.user import ThemeUpdate

OWNER_TG = 777


@pytest.fixture(autouse=True)
def _owner(monkeypatch):
    monkeypatch.setattr(settings, "theme_telegram_ids", str(OWNER_TG))


async def _sees(user, db):
    me = await get_me(user, db)
    return me.holiday_theme, me.theme_scope


@pytest.mark.asyncio
async def test_owner_picks_who_sees_the_theme(db, make_user):
    owner = await make_user(telegram_id=OWNER_TG)
    player = await make_user()
    assert await _sees(owner, db) == (False, "off")
    assert await _sees(player, db) == (False, None)

    for scope, owner_sees, player_sees in (("me", True, False), ("all", True, True), ("off", False, False)):
        me = await switch_theme(ThemeUpdate(scope=scope), owner, db)
        assert (me.holiday_theme, me.theme_scope) == (owner_sees, scope)
        assert await _sees(player, db) == (player_sees, None)


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["user", "organizer", "admin", "superadmin"])
async def test_nobody_else_can_switch_it(db, make_user, role):
    other = await make_user(role=role)
    with pytest.raises(HTTPException) as exc:
        await switch_theme(ThemeUpdate(scope="all"), other, db)
    assert exc.value.status_code == 403
    assert await _sees(other, db) == (False, None)


def test_journal_does_not_call_it_the_rules():
    names = Names({}, {})
    theme = JournalEvent(subject="site_texts", action="update", before={"body": "off"}, after={"key": "holiday_theme", "body": "all"})
    rules = JournalEvent(subject="site_texts", action="insert", after={"key": "rules", "body": "Текст"})
    assert describe(theme, names).title == "Праздничная тема"
    assert describe(rules, names).title == "Правила клуба: добавлено"
