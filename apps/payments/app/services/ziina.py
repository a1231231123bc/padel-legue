import logging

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
    """Async HTTP client for the Ziina Payment API."""

    def __init__(self) -> None:
        self.base_url = settings.ziina_base_url.rstrip("/")
        self.api_key = settings.ziina_api_key
        self.test_mode = settings.ziina_test_mode

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def create_payment_intent(
        self,
        *,
        amount: int,
        currency: str = "AED",
        message: str = "",
        success_url: str,
        cancel_url: str,
        failure_url: str,
    ) -> dict:
        """
        Create a Ziina Payment Intent.

        Args:
            amount: Transaction amount in base currency units (fils).
                    E.g. 150 AED = 15000.
            currency: 3-letter ISO currency code.
            message: Displayed on the hosted payment page.
            success_url: Redirect on successful payment.
                         Use {PAYMENT_INTENT_ID} as placeholder.
            cancel_url: Redirect on cancellation.
            failure_url: Redirect on failure.

        Returns:
            dict with keys: id, redirect_url, status, amount, ...
        """
        payload: dict = {
            "amount": amount,
            "currency_code": currency,
            "message": message,
            "success_url": success_url,
            "cancel_url": cancel_url,
            "failure_url": failure_url,
        }
        if self.test_mode:
            payload["test"] = True

        logger.info("Creating Ziina payment intent: amount=%s %s test=%s", amount, currency, self.test_mode)

        async with httpx.AsyncClient(timeout=ZIINA_TIMEOUT) as client:
            resp = await client.post(
                f"{self.base_url}/payment_intent",
                json=payload,
                headers=self._headers(),
            )

        if resp.status_code >= 400:
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            logger.error("Ziina create intent failed: %s %s", resp.status_code, body)
            raise ZiinaError(
                message=body.get("message", f"Ziina API error {resp.status_code}"),
                status_code=resp.status_code,
                raw=body,
            )

        data = resp.json()
        logger.info("Ziina intent created: id=%s status=%s", data.get("id"), data.get("status"))
        return data

    async def get_payment_intent(self, intent_id: str) -> dict:
        """Fetch current state of a Payment Intent."""
        async with httpx.AsyncClient(timeout=ZIINA_TIMEOUT) as client:
            resp = await client.get(
                f"{self.base_url}/payment_intent/{intent_id}",
                headers=self._headers(),
            )

        if resp.status_code >= 400:
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            raise ZiinaError(
                message=body.get("message", f"Ziina API error {resp.status_code}"),
                status_code=resp.status_code,
                raw=body,
            )
        return resp.json()

    async def create_refund(self, payment_intent_id: str, amount: int) -> dict:
        """
        Issue a refund for a completed Payment Intent.

        Args:
            payment_intent_id: Ziina Payment Intent ID.
            amount: Refund amount in base currency units (fils).
        """
        payload = {
            "payment_intent_id": payment_intent_id,
            "amount": amount,
        }

        logger.info("Creating Ziina refund: intent=%s amount=%s", payment_intent_id, amount)

        async with httpx.AsyncClient(timeout=ZIINA_TIMEOUT) as client:
            resp = await client.post(
                f"{self.base_url}/refund",
                json=payload,
                headers=self._headers(),
            )

        if resp.status_code >= 400:
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            logger.error("Ziina refund failed: %s %s", resp.status_code, body)
            raise ZiinaError(
                message=body.get("message", f"Ziina refund error {resp.status_code}"),
                status_code=resp.status_code,
                raw=body,
            )

        data = resp.json()
        logger.info("Ziina refund created: id=%s", data.get("id"))
        return data


ziina_client = ZiinaClient()
