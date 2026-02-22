"""
Tournament flows:
  - POST /api/v1/tournaments/          — creates a tournament (draft, max_participants = courts*4)
  - POST /api/v1/tournaments/          — courts_count < 1 → 400
  - GET  /api/v1/tournaments/          — lists open tournaments
  - GET  /api/v1/tournaments/?all=true — lists all tournaments
  - GET  /api/v1/tournaments/{id}      — returns full detail
  - GET  /api/v1/tournaments/{id}      — not found → 404
  - POST /api/v1/tournaments/{id}/open — draft → registration (organizer only)
  - POST /api/v1/tournaments/{id}/open — non-organizer → 403
  - POST /api/v1/tournaments/join/{code} — joins tournament
  - POST /api/v1/tournaments/join/{code} — duplicate join → 400
  - POST /api/v1/tournaments/join/{code} — tournament not in registration → 400
  - POST /api/v1/tournaments/{id}/start  — starts tournament, generates matches
  - POST /api/v1/tournaments/{id}/start  — fewer than 4 participants → 400
  - POST /api/v1/tournaments/{id}/start  — non-organizer → 403
"""
import pytest
from httpx import AsyncClient

from tests.conftest import auth

TOURNAMENT_DATE = "2026-09-20"
TOURNAMENT_TIME = "10:00:00"


async def _create_tournament(
    client: AsyncClient,
    tg_id: int = 88001,
    title: str = "Test Cup",
    courts_count: int = 2,
) -> dict:
    r = await client.post(
        "/api/v1/tournaments/",
        json={
            "title": title,
            "description": "A test tournament",
            "format": "round_robin",
            "date": TOURNAMENT_DATE,
            "start_time": TOURNAMENT_TIME,
            "venue_name": "Arena Test",
            "courts_count": courts_count,
        },
        headers=auth(tg_id),
    )
    return r


@pytest.mark.asyncio
async def test_create_tournament(client: AsyncClient) -> None:
    r = await _create_tournament(client)
    assert r.status_code == 201
    data = r.json()
    assert data["title"] == "Test Cup"
    assert data["status"] == "draft"
    assert data["venue_name"] == "Arena Test"
    assert data["courts_count"] == 2
    assert data["max_participants"] == 8  # courts_count * 4
    assert data["entry_code"]  # non-empty


@pytest.mark.asyncio
async def test_create_tournament_invalid_courts_count(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/tournaments/",
        json={
            "title": "Bad Cup",
            "format": "round_robin",
            "date": TOURNAMENT_DATE,
            "start_time": TOURNAMENT_TIME,
            "venue_name": "Nowhere",
            "courts_count": 0,
        },
        headers=auth(88002),
    )
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_list_open_tournaments(client: AsyncClient) -> None:
    # Create a draft tournament — should appear in open list
    await _create_tournament(client, tg_id=88010, title="Open Cup")

    r = await client.get("/api/v1/tournaments/", headers=auth(88010))
    assert r.status_code == 200
    titles = [t["title"] for t in r.json()]
    assert "Open Cup" in titles


@pytest.mark.asyncio
async def test_list_all_tournaments(client: AsyncClient) -> None:
    await _create_tournament(client, tg_id=88011, title="All Cup")

    r = await client.get("/api/v1/tournaments/", params={"all": "true"}, headers=auth(88011))
    assert r.status_code == 200
    assert len(r.json()) >= 1


@pytest.mark.asyncio
async def test_get_tournament(client: AsyncClient) -> None:
    create_r = await _create_tournament(client, tg_id=88020)
    t_id = create_r.json()["id"]

    r = await client.get(f"/api/v1/tournaments/{t_id}", headers=auth(88020))
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == t_id
    assert "participants" in data
    assert "matches" in data
    assert "leaderboard" in data


@pytest.mark.asyncio
async def test_get_tournament_not_found(client: AsyncClient) -> None:
    r = await client.get("/api/v1/tournaments/99999", headers=auth(88021))
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_open_registration(client: AsyncClient) -> None:
    organizer_id = 88030
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]

    r = await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))
    assert r.status_code == 200
    assert r.json()["status"] == "registration"


@pytest.mark.asyncio
async def test_open_registration_non_organizer_forbidden(client: AsyncClient) -> None:
    create_r = await _create_tournament(client, tg_id=88040)
    t_id = create_r.json()["id"]

    r = await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(88041))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_open_registration_already_open(client: AsyncClient) -> None:
    organizer_id = 88042
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]

    await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))
    r = await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_join_tournament(client: AsyncClient) -> None:
    organizer_id = 88050
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]
    entry_code = create_r.json()["entry_code"]

    await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))

    joiner_id = 88051
    r = await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(joiner_id))
    assert r.status_code == 200
    assert r.json()["participant_count"] >= 1


@pytest.mark.asyncio
async def test_join_tournament_duplicate(client: AsyncClient) -> None:
    organizer_id = 88060
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]
    entry_code = create_r.json()["entry_code"]

    await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))

    joiner_id = 88061
    await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(joiner_id))
    r = await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(joiner_id))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_join_tournament_not_in_registration(client: AsyncClient) -> None:
    """Cannot join a draft tournament."""
    create_r = await _create_tournament(client, tg_id=88070)
    entry_code = create_r.json()["entry_code"]

    r = await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(88071))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_join_tournament_invalid_code(client: AsyncClient) -> None:
    r = await client.post("/api/v1/tournaments/join/BADCODE1", headers=auth(88072))
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_start_tournament(client: AsyncClient) -> None:
    """Start with 4 participants — generates matches."""
    organizer_id = 88080
    create_r = await _create_tournament(client, tg_id=organizer_id, courts_count=1)
    t_id = create_r.json()["id"]
    entry_code = create_r.json()["entry_code"]

    await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))

    # Join 4 players
    for tg_id in [88081, 88082, 88083, 88084]:
        await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(tg_id))

    r = await client.post(f"/api/v1/tournaments/{t_id}/start", headers=auth(organizer_id))
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "active"
    assert len(data["matches"]) > 0


@pytest.mark.asyncio
async def test_start_tournament_not_enough_participants(client: AsyncClient) -> None:
    organizer_id = 88090
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]
    entry_code = create_r.json()["entry_code"]

    await client.post(f"/api/v1/tournaments/{t_id}/open", headers=auth(organizer_id))

    # Only 2 participants — not enough
    for tg_id in [88091, 88092]:
        await client.post(f"/api/v1/tournaments/join/{entry_code}", headers=auth(tg_id))

    r = await client.post(f"/api/v1/tournaments/{t_id}/start", headers=auth(organizer_id))
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_start_tournament_non_organizer_forbidden(client: AsyncClient) -> None:
    organizer_id = 88095
    create_r = await _create_tournament(client, tg_id=organizer_id)
    t_id = create_r.json()["id"]

    r = await client.post(f"/api/v1/tournaments/{t_id}/start", headers=auth(88096))
    assert r.status_code == 403
