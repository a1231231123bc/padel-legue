"""MCP server for AI assistants: login, rights and tools, through a real MCP client."""

import base64
import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import func, select

from app import database
from app.config import settings
from app.database import get_db
from app.domains.accounting.auth import accounting_user
from app.domains.assistant import server
from app.domains.assistant.models import AssistantConnection, AssistantToken
from app.domains.tournaments.timeutil import tournament_tz
from app.main import app
from app.models.outbox import Outbox
from app.models.tournament import Tournament

SITE = "https://games.test"
CALLBACK = "https://chatgpt.com/connector/oauth/abc"
VERIFIER = "v" * 50
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")
)
A = "/api/v1/accounting/assistant"


@pytest_asyncio.fixture
async def web(session_factory, monkeypatch):
    """HTTP client for both the MCP app and the main API."""

    async def _db():
        async with session_factory() as s:
            yield s
            await s.commit()

    monkeypatch.setattr(settings, "webapp_url", SITE)
    monkeypatch.setattr(settings, "mcp_enabled", True)
    monkeypatch.setattr(database, "AsyncSessionFactory", session_factory)
    app.dependency_overrides[get_db] = _db

    async def both(scope, receive, send):
        target = app if scope["path"].startswith("/api/") else c.mcp_app
        await target(scope, receive, send)

    async with AsyncClient(transport=ASGITransport(app=both), base_url=SITE) as c:
        c.mcp_app = server.build_app()
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def admin(make_user):
    user = await make_user(first_name="Мария", role="admin")
    app.dependency_overrides[accounting_user] = lambda: user
    return user


async def _register(web, **extra):
    return await web.post("/register", json={
        "client_name": "ChatGPT", "redirect_uris": [CALLBACK],
        "token_endpoint_auth_method": "none", **extra,
    })


async def _authorize(web, client_id, **extra):
    r = await web.get("/authorize", params={
        "client_id": client_id, "redirect_uri": CALLBACK, "response_type": "code",
        "code_challenge": CHALLENGE, "code_challenge_method": "S256", "state": "s1",
        "resource": f"{SITE}/mcp", **extra,
    })
    assert r.status_code == 302, r.text
    return r.headers["location"]


async def _code(web, client_id):
    page = urlsplit(await _authorize(web, client_id))
    assert page.path == "/accounting/connect"
    request = parse_qs(page.query)["request"][0]
    shown = (await web.post(f"{A}/request", json={"request": request})).json()
    assert shown == {"name": "ChatGPT", "site": "chatgpt.com"}
    r = await web.post(f"{A}/answer", json={"request": request, "allow": True})
    back = r.json()["redirect"]
    assert back.startswith(CALLBACK)
    query = parse_qs(urlsplit(back).query)
    assert query["state"] == ["s1"]
    return query["code"][0]


async def _token(web, client_id, **form):
    return await web.post("/token", data={"client_id": client_id, **form})


async def _trade(web, client_id, code, **extra):
    return await _token(web, client_id, **{
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": CALLBACK, "code_verifier": VERIFIER, **extra,
    })


@pytest_asyncio.fixture
async def login(web, admin):
    client_id = (await _register(web)).json()["client_id"]
    r = await _trade(web, client_id, await _code(web, client_id))
    assert r.status_code == 200, r.text
    return {"client_id": client_id, **r.json()}


@pytest.fixture
def call(web, login):
    """Call a tool the way ChatGPT does; returns (is_error, data or text)."""

    async def _call(tool, **args):
        web.headers["Authorization"] = f"Bearer {login['access_token']}"
        web.mcp_app = server.build_app()  # each one can run only once
        async with web.mcp_app.router.lifespan_context(web.mcp_app):
            async with Client(streamable_http_client(f"{SITE}/mcp", http_client=web)) as c:
                r = await c.call_tool(tool, args)
        return r.is_error, r.content[0].text if r.is_error else r.structured_content

    return _call


def _game(days=7, **extra):
    day = server._today() + timedelta(days=days)
    return {
        "title": "Американо", "date": str(day), "start_time": "19:00", "venue": "Bloom",
        "courts": 2, "price_aed": 120, **extra,
    }


async def test_unauthorized_call_points_to_the_login(web):
    r = await web.post("/mcp", json={})
    assert r.status_code == 401
    where = f"{SITE}/.well-known/oauth-protected-resource/mcp"
    assert f'resource_metadata="{where}"' in r.headers["www-authenticate"]
    resource = (await web.get(where)).json()
    assert resource["resource"] == f"{SITE}/mcp"
    issuer = resource["authorization_servers"][0].rstrip("/")
    meta = (await web.get(f"{issuer}/.well-known/oauth-authorization-server")).json()
    assert meta["code_challenge_methods_supported"] == ["S256"]
    assert meta["registration_endpoint"] == f"{SITE}/register"


@pytest.mark.parametrize("uri", [
    "https://evil.example/cb", "https://chatgpt.com.evil.example/cb", "http://chatgpt.com/cb",
    "https://chatgpt.com@evil.example/cb",
])
async def test_only_known_sites_can_register(web, uri):
    r = await _register(web, redirect_uris=[CALLBACK, uri])
    assert (r.status_code, r.json()["error"]) == (400, "invalid_redirect_uri")


async def test_local_programs_may_change_port(web):
    r = await _register(web, redirect_uris=["http://localhost:3118/callback"])
    client_id = r.json()["client_id"]
    await _authorize(web, client_id, redirect_uri="http://localhost:9999/callback")
    r = await web.get("/authorize", params={
        "client_id": client_id, "redirect_uri": "http://localhost:9999/other",
        "response_type": "code", "code_challenge": CHALLENGE,
    })
    assert r.status_code == 400


async def test_code_works_once_and_needs_the_verifier(web, admin):
    client_id = (await _register(web)).json()["client_id"]
    code = await _code(web, client_id)
    assert (await _trade(web, client_id, code, code_verifier="x" * 50)).status_code == 400
    other = (await _register(web)).json()["client_id"]
    assert (await _trade(web, other, code)).status_code == 400
    assert (await _trade(web, client_id, code)).status_code == 200
    assert (await _trade(web, client_id, code)).json()["error"] == "invalid_grant"


async def test_refusal_and_forged_request(web, admin, db):
    client_id = (await _register(web)).json()["client_id"]
    page = urlsplit(await _authorize(web, client_id))
    request = parse_qs(page.query)["request"][0]
    r = await web.post(f"{A}/answer", json={"request": request, "allow": False})
    assert "error=access_denied" in r.json()["redirect"]
    assert await db.scalar(select(func.count()).select_from(AssistantToken)) == 0
    r = await web.post(f"{A}/answer", json={"request": request[:-3] + "abc", "allow": True})
    assert r.status_code == 400
    assert "invalid_target" in await _authorize(web, client_id, resource="https://other.test/mcp")


async def test_refresh_replaces_the_token(web, login, db):
    refresh = {"grant_type": "refresh_token", "refresh_token": login["refresh_token"]}
    r = await _token(web, login["client_id"], **refresh)
    assert r.status_code == 200 and r.json()["refresh_token"] != login["refresh_token"]
    old = await db.scalar(select(func.min(AssistantToken.expires_at)).where(
        AssistantToken.kind == "refresh"))
    new = await db.scalar(select(func.max(AssistantToken.expires_at)).where(
        AssistantToken.kind == "refresh"))
    assert new - old > timedelta(days=80)  # the old one is about to expire


async def test_disconnect_and_lost_rights(web, login, admin, make_user, db):
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    listed = (await web.get(A)).json()
    assert listed["url"] == f"{SITE}/mcp"
    [connection] = listed["connections"]
    assert connection["name"] == "ChatGPT"

    admin.role = "user"
    db.add(admin)
    await db.commit()
    assert (await web.post("/mcp", json={}, headers=headers)).status_code == 401

    # Someone else's connection stays
    other = await make_user(role="admin")
    app.dependency_overrides[accounting_user] = lambda: other
    await web.delete(f"{A}/{connection['id']}")
    assert await db.scalar(select(func.count()).select_from(AssistantConnection)) == 1
    app.dependency_overrides[accounting_user] = lambda: admin
    await web.delete(f"{A}/{connection['id']}")
    assert await db.scalar(select(func.count()).select_from(AssistantToken)) == 0


async def test_disconnected_assistant_is_refused(web, login):
    [connection] = (await web.get(A)).json()["connections"]
    await web.delete(f"{A}/{connection['id']}")
    r = await web.post(
        "/mcp", json={}, headers={"Authorization": f"Bearer {login['access_token']}"}
    )
    assert r.status_code == 401


async def test_ten_games_at_once(call, admin, db):
    games = [_game(days=7 * i, title=f"Игра {i}", rounds=5) for i in range(1, 11)]
    error, data = await call("create_games", games=games)
    assert not error, data
    assert [g["title"] for g in data["created"]] == [g["title"] for g in games]
    assert {(g["status"], g["max_players"], g["price_aed"]) for g in data["created"]} == {
        ("draft", 8, 120)
    }
    assert {g["levels"] for g in data["created"]} == {"D-…C+"}
    t = await db.get(Tournament, data["created"][0]["id"])
    assert (t.organizer_id, t.start_time, t.format_settings["rounds"]) == (admin.id, "19:00:00", 5)
    # Two messages: the assistant was connected, ten games were created
    assert await db.scalar(select(func.count()).select_from(Outbox)) == 2

    error, text = await call("create_games", games=games)
    assert error and "уже есть" in text
    _, data = await call("list_games", limit=3)
    assert (data["total"], [g["title"] for g in data["games"]]) == (10, ["Игра 1", "Игра 2", "Игра 3"])


@pytest.mark.parametrize("bad", [
    {"date": "2020-01-01"}, {"min_level": "C", "max_level": "D"}, {"rounds": 500},
    {"format": "round_robin", "rounds": 3}, {"start_time": "25:00"}, {"price_aed": 0},
    {"courst": 3},
])
async def test_one_bad_game_creates_nothing(call, db, bad):
    error, text = await call("create_games", games=[_game(), _game(title="Плохая", **bad)])
    assert error, text
    assert await db.scalar(select(func.count()).select_from(Tournament)) == 0


async def test_a_game_from_draft_to_score(call, make_user, db):
    _, data = await call("create_games", games=[_game(courts=1)])
    game_id = data["created"][0]["id"]
    later = str(server.dt.datetime.now(tournament_tz()).date() + timedelta(days=30))
    error, game = await call("update_game", game_id=game_id, changes={"date": later, "price_aed": 90})
    assert not error, game
    assert (game["date"], game["price_aed"], game["start_time"]) == (later, 90, "19:00")

    _, data = await call("open_registration", game_ids=[game_id, 999])
    assert [r["opened"] for r in data["results"]] == [True, False]

    anna = await make_user(first_name="Анна", last_name="Белова")
    _, data = await call("find_players", query="анна б")
    assert [p["user_id"] for p in data["players"]] == [anna.id]
    players = [{"user_id": anna.id}, {"user_id": anna.id}, {"name": "Б"}, {"name": "В"}, {"name": "Г"}]
    _, data = await call("add_players", game_id=game_id, players=players)
    assert [r["added"] for r in data["results"]] == [True, False, True, True, True]
    assert data["game"]["players"] == 4

    error, game = await call("start_game", game_id=game_id)
    assert not error, game
    match = game["matches"][0]
    score = {"game_id": game_id, "match_id": match["match_id"]}
    error, game = await call("submit_score", **score, sets=[{"team1": 12, "team2": 12}])
    assert not error, game  # a draw is fine in Americano
    assert (game["matches"][0]["score"], game["matches"][0]["winner_team"]) == ("12-12", None)
    error, _ = await call(
        "submit_score", **score, sets=[{"team1": 14, "team2": 10}], winner_team=2
    )
    assert error
    error, game = await call("submit_score", **score, sets=[{"team1": 14, "team2": 10}])
    assert not error, game
    assert (game["matches"][0]["score"], game["matches"][0]["winner_team"]) == ("14-10", 1)
    assert [e["points"] for e in game["table"]] == [14, 14, 10, 10]

    error, game = await call("cancel_game", game_id=game_id)
    assert not error and game["status"] == "cancelled"


async def test_off_by_default(web, admin, monkeypatch):
    monkeypatch.setattr(settings, "mcp_enabled", False)
    assert (await web.get(A)).status_code == 404
