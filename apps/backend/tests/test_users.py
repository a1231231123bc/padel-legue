"""
User flows:
  - GET /api/v1/users/me — auto-creates user on first request (dev auth)
  - Second call with same tg_id returns same user (upsert, not duplicate)
  - Missing auth header → 422
"""
import pytest
from httpx import AsyncClient

from tests.conftest import auth


@pytest.mark.asyncio
async def test_me_creates_user(client: AsyncClient) -> None:
    r = await client.get("/api/v1/users/me", headers=auth(99001))
    assert r.status_code == 200
    data = r.json()
    assert data["telegram_id"] == 99001
    assert data["first_name"] == "Dev User"


@pytest.mark.asyncio
async def test_me_upsert_idempotent(client: AsyncClient) -> None:
    """Two calls with the same tg_id should return the same user id."""
    r1 = await client.get("/api/v1/users/me", headers=auth(99002))
    r2 = await client.get("/api/v1/users/me", headers=auth(99002))
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


@pytest.mark.asyncio
async def test_me_no_auth(client: AsyncClient) -> None:
    r = await client.get("/api/v1/users/me")
    assert r.status_code == 422
