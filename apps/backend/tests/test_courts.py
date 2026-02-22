"""
Court flows:
  - GET /api/v1/courts/ — returns list (may be empty in test DB)
  - GET /api/v1/courts/{id} — returns single court
  - GET /api/v1/courts/{id} with non-existent id → 404
  - GET /api/v1/courts/{id}/slots — returns list of slot objects
  - No auth → 422
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth


@pytest.mark.asyncio
async def test_list_courts_empty(client: AsyncClient) -> None:
    r = await client.get("/api/v1/courts/", headers=auth())
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@pytest.mark.asyncio
async def test_get_court(client: AsyncClient, court) -> None:
    r = await client.get(f"/api/v1/courts/{court.id}", headers=auth())
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == court.id
    assert data["name"] == "Test Court"
    assert data["court_type"] == "indoor"


@pytest.mark.asyncio
async def test_get_court_not_found(client: AsyncClient) -> None:
    r = await client.get("/api/v1/courts/99999", headers=auth())
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_get_slots(client: AsyncClient, court) -> None:
    r = await client.get(
        f"/api/v1/courts/{court.id}/slots",
        params={"date": "2026-06-01"},
        headers=auth(),
    )
    assert r.status_code == 200
    slots = r.json()
    assert isinstance(slots, list)
    # All slots have required fields
    if slots:
        assert "time" in slots[0]
        assert "is_available" in slots[0]


@pytest.mark.asyncio
async def test_courts_no_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/courts/")
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_list_courts_with_filter(client: AsyncClient, court) -> None:
    r = await client.get(
        "/api/v1/courts/",
        params={"court_type": "indoor"},
        headers=auth(),
    )
    assert r.status_code == 200
    data = r.json()
    assert all(c["court_type"] == "indoor" for c in data)
