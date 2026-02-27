"""
Payment service tests.
All Ziina HTTP calls are mocked — tests verify our logic, not Ziina's API.
"""

import hashlib
import hmac
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient, Response

from app.config import settings

MOCK_INTENT = {
    "id": "test-intent-001",
    "account_id": "acc-001",
    "amount": 15000,
    "tip_amount": 0,
    "currency_code": "AED",
    "status": "requires_payment_instrument",
    "redirect_url": "https://pay.ziina.com/payment_intent/test-intent-001",
    "operation_id": "test-intent-001",
    "created_at": "1772222933723",
}


# ── Helpers ──────────────────────────────────────────────────────

def _dev_auth_header(tg_id: int = 150148208) -> dict[str, str]:
    return {"X-Init-Data": f"dev:{tg_id}"}


def _make_ziina_response(data: dict, status_code: int = 200) -> MagicMock:
    resp = MagicMock(spec=Response)
    resp.status_code = status_code
    resp.json.return_value = data
    resp.headers = {"content-type": "application/json"}
    return resp


def _webhook_signature(body: bytes) -> str:
    return hmac.new(
        settings.ziina_webhook_secret.encode(), body, hashlib.sha256
    ).hexdigest()


# ── POST /create ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_payment_success(client: AsyncClient, mock_ziina):
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))

    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ziina_intent_id"] == "test-intent-001"
    assert data["redirect_url"] == "https://pay.ziina.com/payment_intent/test-intent-001"
    assert data["amount"] == 15000
    assert data["currency"] == "AED"


@pytest.mark.asyncio
async def test_create_payment_booking_not_found(client: AsyncClient, mock_ziina):
    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 999},
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_create_payment_wrong_user(client: AsyncClient, mock_ziina):
    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(tg_id=99999),
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_payment_idempotent(client: AsyncClient, mock_ziina):
    """Second call for same booking returns existing payment, not a new one."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))

    resp1 = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )
    resp2 = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )
    assert resp1.json()["payment_id"] == resp2.json()["payment_id"]
    # Ziina should only be called once
    assert mock_ziina.post.call_count == 1


@pytest.mark.asyncio
async def test_create_payment_no_auth(client: AsyncClient, mock_ziina):
    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
    )
    assert resp.status_code == 401


# ── POST /webhook ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_webhook_completed(client: AsyncClient, mock_ziina):
    """Payment completed via webhook → booking confirmed."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {"id": "test-intent-001", "status": "completed"},
    }).encode()

    resp = await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )
    assert resp.status_code == 200
    assert resp.json()["payment_status"] == "completed"

    # Verify payment status updated
    status_resp = await client.get(
        "/api/v1/payments/1/status",
        headers=_dev_auth_header(),
    )
    assert status_resp.json()["status"] == "completed"
    assert status_resp.json()["paid_at"] is not None


@pytest.mark.asyncio
async def test_webhook_failed(client: AsyncClient, mock_ziina):
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {
            "id": "test-intent-001",
            "status": "failed",
            "latest_error": {"message": "Card declined", "code": "400"},
        },
    }).encode()

    resp = await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )
    assert resp.status_code == 200
    assert resp.json()["payment_status"] == "failed"


@pytest.mark.asyncio
async def test_webhook_idempotent(client: AsyncClient, mock_ziina):
    """Repeated completed webhook doesn't reprocess."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {"id": "test-intent-001", "status": "completed"},
    }).encode()
    headers = {
        "Content-Type": "application/json",
        "X-Hmac-Signature": _webhook_signature(payload),
    }

    resp1 = await client.post("/api/v1/payments/webhook", content=payload, headers=headers)
    resp2 = await client.post("/api/v1/payments/webhook", content=payload, headers=headers)

    assert resp1.json()["payment_status"] == "completed"
    assert resp2.json()["status"] == "already_processed"


@pytest.mark.asyncio
async def test_webhook_bad_signature(client: AsyncClient, mock_ziina):
    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {"id": "test-intent-001", "status": "completed"},
    }).encode()

    resp = await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": "bad-signature",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_webhook_unknown_intent(client: AsyncClient):
    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {"id": "nonexistent-intent", "status": "completed"},
    }).encode()

    resp = await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_webhook_irrelevant_event(client: AsyncClient):
    payload = json.dumps({
        "event": "some.other.event",
        "data": {},
    }).encode()

    resp = await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ignored"


# ── GET /{id}/status ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_status_polls_ziina(client: AsyncClient, mock_ziina):
    """Status endpoint polls Ziina if payment is not terminal."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))

    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    # Ziina says it's now completed
    mock_ziina.get = AsyncMock(return_value=_make_ziina_response({
        **MOCK_INTENT,
        "status": "completed",
    }))

    resp = await client.get(
        "/api/v1/payments/1/status",
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_get_status_not_found(client: AsyncClient):
    resp = await client.get(
        "/api/v1/payments/999/status",
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 404


# ── POST /refund ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_refund_success(client: AsyncClient, mock_ziina):
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    # Complete the payment via webhook first
    payload = json.dumps({
        "event": "payment_intent.status.updated",
        "data": {"id": "test-intent-001", "status": "completed"},
    }).encode()
    await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )

    # Now refund
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response({
        "id": "refund-001", "status": "completed", "amount": 15000,
    }))

    resp = await client.post(
        "/api/v1/payments/refund",
        json={"payment_id": 1},
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 200
    assert resp.json()["refund_id"] == "refund-001"
    assert resp.json()["amount"] == 15000


@pytest.mark.asyncio
async def test_refund_not_completed(client: AsyncClient, mock_ziina):
    """Can't refund a payment that hasn't been completed."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    resp = await client.post(
        "/api/v1/payments/refund",
        json={"payment_id": 1},
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 400
