"""Bot messages, notifications and errors in the player's language."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.i18n import Msg, normalize_lang, tr
from app.i18n_en import EN
from app.main import app
from app.models.notification import Notification
from app.models.outbox import Outbox
from app.models.tournament import Tournament, TournamentFormat, TournamentStatus
from app.services import telegram_notifications

CHAT = -100777


@pytest.fixture(autouse=True)
def _config(monkeypatch):
    async def _no_send(**_kwargs):
        return None

    monkeypatch.setattr(settings, "attendance_confirm_hours", 0)
    monkeypatch.setattr(telegram_notifications, "edit_telegram_message", _no_send)


@pytest.fixture
async def client(session_factory):
    async def _db():
        async with session_factory() as s:
            yield s
            await s.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://t/api/v1") as c:
        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_current_user] = lambda: c.user
        yield c
    app.dependency_overrides.clear()


async def _tournament(db, organizer, places=4) -> Tournament:
    t = Tournament(
        title="Cup", format=TournamentFormat.americano, status=TournamentStatus.registration,
        date="2027-03-10", start_time="19:00:00", organizer_id=organizer.id, venue_name="Bloom",
        courts_count=1, min_level="D-", max_level="C+", format_settings={"mixed_pairs": True},
        max_participants=places,
    )
    db.add(t)
    await db.commit()
    return t


def test_normalize_lang():
    assert normalize_lang("en-US") == "en"
    assert normalize_lang("uk") == "ru"
    assert normalize_lang("de") == "en"
    assert normalize_lang(None) is None


def test_every_english_line_keeps_its_placeholders():
    for ru, en in EN.items():
        for name in ("{title}", "{name}", "{n}", "{code}", "{date}", "{time}"):
            assert (name in ru) == (name in en), ru


def test_msg_renders_per_language():
    m = Msg("✅ Вы записались на {title}", title="Cup")
    assert m.render("ru") == "✅ Вы записались на Cup"
    assert m.render("en") == "✅ You're signed up for Cup"
    assert tr("Нет такого текста", "en") == "Нет такого текста"  # falls back to Russian


async def test_each_player_hears_in_their_language(client, db, session_factory, make_user):
    org = await make_user(first_name="Org", role="admin", community_chat_id=CHAT, language="en")
    t = await _tournament(db, org)
    ivan = await make_user(first_name="Ivan", gender="male", language="ru")
    john = await make_user(first_name="John", gender="male", language="en")
    for client.user in (ivan, john):
        r = await client.post(f"/tournaments/join/{t.entry_code}")
        assert r.status_code == 200, r.text

    async with session_factory() as s:
        notes = {n.user_id: n.title for n in (await s.execute(select(Notification))).scalars()}
        sent = [r.payload for r in (await s.execute(select(Outbox).order_by(Outbox.id))).scalars()]
    assert notes[ivan.id].startswith("✅ Вы зарегистрированы")
    assert notes[john.id].startswith("✅ You're registered")
    to = {p["chat_id"]: p for p in sent}
    assert to[john.telegram_id]["button_text"] == "Open tournament"
    assert to[ivan.telegram_id]["button_text"] == "Открыть турнир"
    # Roster notices go to the organizer, in their language, and not to the group.
    to_org = [p["text"] for p in sent if p["chat_id"] == org.telegram_id]
    assert to_org and all("New sign-up" in text for text in to_org)
    assert CHAT not in to


async def test_errors_follow_x_lang(client, db, make_user):
    org = await make_user(first_name="Org", role="admin")
    t = await _tournament(db, org)
    client.user = await make_user(first_name="NoGender")
    url = f"/tournaments/join/{t.entry_code}"
    r = await client.post(url, headers={"X-Lang": "en"})
    assert r.json()["detail"] == "Set your gender in your profile: this tournament uses mixed pairs"
    r = await client.post(url, headers={"X-Lang": "ru"})
    assert r.json()["detail"] == "Укажите пол в профиле: в этом турнире микс-пары"


async def test_app_switch_is_saved(client, make_user):
    client.user = await make_user(first_name="Kate")
    r = await client.patch("/users/me", json={"language": "en"})
    assert r.status_code == 200 and r.json()["language"] == "en"


async def test_bot_language_pick_is_saved(client, db, make_user, monkeypatch):
    monkeypatch.setattr(settings, "bot_secret", "s3cret")
    user = await make_user(first_name="Omar", language="ru")
    body = {"telegram_id": user.telegram_id, "first_name": "Omar", "language": "en"}
    r = await client.post("/internal/set-language", json=body)
    assert r.status_code in (401, 403)
    r = await client.post("/internal/set-language", json=body, headers={"X-Bot-Secret": "s3cret"})
    assert r.json() == {"ok": True, "language": "en"}
    await db.refresh(user)
    assert user.language == "en"

    # someone who never opened the app gets an account with that language
    new = {"telegram_id": 987654, "first_name": "New", "language": "en"}
    r = await client.post("/internal/set-language", json=new, headers={"X-Bot-Secret": "s3cret"})
    assert r.json()["language"] == "en"
