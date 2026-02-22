"""
Booking flows:
  - POST /api/v1/bookings/ — creates a booking for an available slot
  - POST /api/v1/bookings/ — duplicate slot → 409
  - GET  /api/v1/bookings/ — lists bookings for the current user
  - GET  /api/v1/bookings/{id} — returns a single booking
  - GET  /api/v1/bookings/{id} — other user's booking → 403
  - POST /api/v1/bookings/{id}/cancel — cancels a booking
  - POST /api/v1/bookings/{id}/cancel — already cancelled → 400
"""
import pytest
from httpx import AsyncClient

from tests.conftest import auth

BOOKING_DATE = "2026-09-15"
BOOKING_TIME = "10:00:00"


async def _create_booking(client: AsyncClient, court_id: int, tg_id: int = 77001) -> dict:
    r = await client.post(
        "/api/v1/bookings/",
        json={
            "court_id": court_id,
            "date": BOOKING_DATE,
            "start_time": BOOKING_TIME,
            "duration_hours": 1,
        },
        headers=auth(tg_id),
    )
    return r


@pytest.mark.asyncio
async def test_create_booking(client: AsyncClient, court) -> None:
    r = await _create_booking(client, court.id)
    assert r.status_code == 201
    data = r.json()
    assert data["court_id"] == court.id
    assert data["status"] == "pending"
    assert data["code"].startswith("PDB-")
    assert data["total_price"] == court.price_per_hour * 1


@pytest.mark.asyncio
async def test_create_booking_duplicate_slot(client: AsyncClient, court) -> None:
    """Second booking on the same slot should fail with 409."""
    r1 = await _create_booking(client, court.id, tg_id=77010)
    assert r1.status_code == 201
    r2 = await _create_booking(client, court.id, tg_id=77011)
    assert r2.status_code == 409


@pytest.mark.asyncio
async def test_create_booking_court_not_found(client: AsyncClient) -> None:
    r = await client.post(
        "/api/v1/bookings/",
        json={
            "court_id": 99999,
            "date": BOOKING_DATE,
            "start_time": "11:00:00",
            "duration_hours": 1,
        },
        headers=auth(77020),
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_list_my_bookings(client: AsyncClient, court) -> None:
    # Create one booking, then list
    tg_id = 77030
    await _create_booking(client, court.id, tg_id=tg_id)
    r = await client.get("/api/v1/bookings/", headers=auth(tg_id))
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1
    assert all(b["court_id"] == court.id for b in data)


@pytest.mark.asyncio
async def test_get_booking(client: AsyncClient, court) -> None:
    tg_id = 77040
    create_r = await _create_booking(client, court.id, tg_id=tg_id)
    booking_id = create_r.json()["id"]

    r = await client.get(f"/api/v1/bookings/{booking_id}", headers=auth(tg_id))
    assert r.status_code == 200
    assert r.json()["id"] == booking_id


@pytest.mark.asyncio
async def test_get_booking_other_user_forbidden(client: AsyncClient, court) -> None:
    tg_id_owner = 77050
    tg_id_other = 77051
    create_r = await _create_booking(client, court.id, tg_id=tg_id_owner)
    booking_id = create_r.json()["id"]

    r = await client.get(f"/api/v1/bookings/{booking_id}", headers=auth(tg_id_other))
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_cancel_booking(client: AsyncClient, court) -> None:
    tg_id = 77060
    create_r = await _create_booking(client, court.id, tg_id=tg_id)
    booking_id = create_r.json()["id"]

    r = await client.post(f"/api/v1/bookings/{booking_id}/cancel", headers=auth(tg_id))
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_cancel_booking_already_cancelled(client: AsyncClient, court) -> None:
    tg_id = 77070
    create_r = await _create_booking(client, court.id, tg_id=tg_id)
    booking_id = create_r.json()["id"]

    await client.post(f"/api/v1/bookings/{booking_id}/cancel", headers=auth(tg_id))
    r2 = await client.post(f"/api/v1/bookings/{booking_id}/cancel", headers=auth(tg_id))
    assert r2.status_code == 400


@pytest.mark.asyncio
async def test_list_bookings_status_filter(client: AsyncClient, court) -> None:
    tg_id = 77080
    await _create_booking(client, court.id, tg_id=tg_id)

    r = await client.get(
        "/api/v1/bookings/",
        params={"status": "pending"},
        headers=auth(tg_id),
    )
    assert r.status_code == 200
    assert all(b["status"] == "pending" for b in r.json())
