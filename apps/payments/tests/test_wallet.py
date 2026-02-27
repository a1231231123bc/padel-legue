"""
Wallet tests: cancel→credit, wallet payment, balance checks.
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


# ── GET /wallet ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_wallet_starts_at_zero(client: AsyncClient):
    resp = await client.get("/api/v1/wallet", headers=_dev_auth_header())
    assert resp.status_code == 200
    data = resp.json()
    assert data["balance"] == 0
    assert data["currency"] == "AED"


# ── Cancel booking → wallet credit ──────────────────────────────

@pytest.mark.asyncio
async def test_cancel_credits_wallet(client: AsyncClient, mock_ziina):
    """Pay via Ziina → cancel → money goes to wallet, not back to card."""
    # 1. Create payment
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    # 2. Complete via webhook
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

    # 3. Cancel → should credit wallet
    resp = await client.post(
        "/api/v1/payments/cancel",
        json={"payment_id": 1},
        headers=_dev_auth_header(),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "cancelled"
    assert data["credited_amount"] == 15000

    # 4. Check wallet balance
    wallet_resp = await client.get("/api/v1/wallet", headers=_dev_auth_header())
    assert wallet_resp.json()["balance"] == 15000
    assert "150.00 AED" in wallet_resp.json()["balance_display"]

    # 5. Check transaction history
    tx_resp = await client.get("/api/v1/wallet/transactions", headers=_dev_auth_header())
    txs = tx_resp.json()["transactions"]
    assert len(txs) == 1
    assert txs[0]["type"] == "cancellation_credit"
    assert txs[0]["amount"] == 15000


# ── Pay from wallet balance ──────────────────────────────────────

@pytest.mark.asyncio
async def test_pay_from_wallet(client: AsyncClient, mock_ziina):
    """If wallet has enough balance, pay instantly without Ziina."""
    # 1. Create and complete a Ziina payment first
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
    await client.post(
        "/api/v1/payments/webhook",
        content=payload,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": _webhook_signature(payload),
        },
    )

    # 2. Cancel → credit 15000 to wallet
    await client.post(
        "/api/v1/payments/cancel",
        json={"payment_id": 1},
        headers=_dev_auth_header(),
    )

    # 3. Create a new booking (need to insert another pending booking)
    from sqlalchemy import text

    from app.database import get_db
    from app.main import app

    # Get a DB session through the override
    async for db in app.dependency_overrides[get_db]():
        await db.execute(text(
            "INSERT INTO bookings (id, code, court_id, organizer_id, date, start_time, end_time, "
            "total_price, status) VALUES "
            "(2, 'PDB-TEST2', 1, 1, '2026-03-02', '12:00', '13:00', 150.0, 'pending')"
        ))
        await db.commit()

    # 4. Pay for new booking → should use wallet, no Ziina call
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))
    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 2},
        headers=_dev_auth_header(),
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["redirect_url"] == ""  # no Ziina redirect needed
    assert data["ziina_intent_id"].startswith("wallet-")

    # Ziina should NOT have been called
    mock_ziina.post.assert_not_called()

    # 5. Wallet balance should be 0 now
    wallet_resp = await client.get("/api/v1/wallet", headers=_dev_auth_header())
    assert wallet_resp.json()["balance"] == 0


# ── Insufficient balance → Ziina ─────────────────────────────────

@pytest.mark.asyncio
async def test_insufficient_wallet_falls_through_to_ziina(client: AsyncClient, mock_ziina):
    """If wallet balance is 0, payment goes through Ziina as before."""
    mock_ziina.post = AsyncMock(return_value=_make_ziina_response(MOCK_INTENT))

    resp = await client.post(
        "/api/v1/payments/create",
        json={"booking_id": 1},
        headers=_dev_auth_header(),
    )

    assert resp.status_code == 200
    assert resp.json()["redirect_url"] != ""
    assert not resp.json()["ziina_intent_id"].startswith("wallet-")
    mock_ziina.post.assert_called_once()
