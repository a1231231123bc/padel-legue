"""
Lightweight Telegram WebApp auth for the payments service.
Validates X-Init-Data header using the same algorithm as the main backend.
"""

import hashlib
import hmac
import json
from urllib.parse import parse_qsl

from fastapi import Header, HTTPException, status

from app.config import settings


def _verify_telegram_init_data(init_data: str) -> dict:
    params = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = params.pop("hash", None)
    if not received_hash:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing hash")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid initData")

    return json.loads(params.get("user", "{}"))


async def get_telegram_user(
    x_init_data: str | None = Header(None, alias="X-Init-Data"),
) -> dict:
    """
    Extract Telegram user from X-Init-Data header.
    Returns dict with at minimum {"id": <telegram_id>}.
    In dev mode, accepts 'dev:<tg_id>' shortcut.
    """
    if not x_init_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Telegram initData",
        )

    if settings.environment == "development" and x_init_data.startswith("dev:"):
        tg_id = int(x_init_data.split(":")[1])
        return {"id": tg_id, "first_name": "Dev User"}

    return _verify_telegram_init_data(x_init_data)
