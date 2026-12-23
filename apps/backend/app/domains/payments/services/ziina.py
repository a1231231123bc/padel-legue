"""Async HTTP client for the Ziina Payment API.

Migrated from ``apps/payments/app/services/ziina.py`` 2026-05.
"""

import logging
from datetime import datetime

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

ZIINA_TIMEOUT = 30.0


class ZiinaError(Exception):
    def __init__(self, message: str, status_code: int | None = None, raw: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.raw = raw or {}


class ZiinaClient:
    def __init__(self, api_key: str) -> None:
        self.base_url = settings.ziina_base_url.rstrip("/")
        self.api_key = api_key
        self.test_mode = settings.ziina_test_mode

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        try:
            async with httpx.AsyncClient(timeout=ZIINA_TIMEOUT) as client:
                resp = await client.request(
                    method, f"{self.base_url}{path}", json=payload, headers=self._headers()
                )
        except httpx.HTTPError as e:
            raise ZiinaError(f"Ziina is not reachable: {type(e).__name__}") from e
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400 or not isinstance(body, dict) or not body:
            body = body if isinstance(body, dict) else {}
            logger.error("Ziina %s %s failed: %s %s", method, path, resp.status_code, body)
            raise ZiinaError(
                message=body.get("message", f"Ziina API error {resp.status_code}"),
                status_code=resp.status_code,
                raw=body,
            )
        return body

    async def create_payment_intent(
        self,
        *,
        amount: int,
        currency: str,
        message: str = "",
        success_url: str,
        cancel_url: str,
        failure_url: str,
        expires_at: datetime,
    ) -> dict:
        payload: dict = {
            "amount": amount,
            "currency_code": currency,
            "message": message,
            "success_url": success_url,
            "cancel_url": cancel_url,
            "failure_url": failure_url,
            "expiry": str(int(expires_at.timestamp() * 1000)),
        }
        if self.test_mode:
            payload["test"] = True

        logger.info(
            "Creating Ziina payment intent: amount=%s %s test=%s",
            amount, currency, self.test_mode,
        )
        data = await self._request("POST", "/payment_intent", payload)
        logger.info("Ziina intent created: id=%s status=%s", data.get("id"), data.get("status"))
        return data

    async def get_payment_intent(self, intent_id: str) -> dict:
        return await self._request("GET", f"/payment_intent/{intent_id}")

    async def create_refund(
        self, refund_id: str, payment_intent_id: str, amount: int, currency: str
    ) -> dict:
        """``refund_id`` is our UUID: the same one sent again does not refund twice."""
        payload: dict = {
            "id": refund_id,
            "payment_intent_id": payment_intent_id,
            "amount": amount,
            "currency_code": currency,
        }
        if self.test_mode:
            payload["test"] = True
        logger.info("Creating Ziina refund: intent=%s amount=%s", payment_intent_id, amount)
        data = await self._request("POST", "/refund", payload)
        logger.info("Ziina refund: id=%s status=%s", data.get("id"), data.get("status"))
        return data

    async def get_refund(self, refund_id: str) -> dict:
        return await self._request("GET", f"/refund/{refund_id}")


def client_for(account_no: int) -> ZiinaClient:
    """The Ziina account a payment belongs to. Never falls back to another one."""
    for account in settings.ziina_accounts:
        if account.no == account_no and account.api_key:
            return ZiinaClient(account.api_key)
    raise ZiinaError(f"Ziina account {account_no} is not set up")
