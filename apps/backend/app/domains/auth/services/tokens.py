"""JWT issue/verify — our own session tokens (HS256, signed with SECRET_KEY).

Access token is short-lived and carries the user id (``sub``). Refresh token
is long-lived and only usable at ``/auth/refresh``. League context is NOT in
the token — it is per-request (``X-League-Id``).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from jwt import PyJWTError as JWTError

from app.config import settings

ALGORITHM = "HS256"


class TokenError(Exception):
    pass


def _encode(sub: int, token_type: str, ttl: timedelta) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(sub),
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def issue_access(user_id: int) -> str:
    return _encode(user_id, "access", timedelta(minutes=settings.jwt_access_ttl_minutes))


def issue_refresh(user_id: int) -> str:
    return _encode(user_id, "refresh", timedelta(days=settings.jwt_refresh_ttl_days))


def decode(token: str, *, expected_type: str) -> int:
    """Return the user id from a valid token of the expected type."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise TokenError(f"Invalid token: {exc}") from exc
    if payload.get("type") != expected_type:
        raise TokenError(f"Expected {expected_type} token, got {payload.get('type')}")
    sub = payload.get("sub")
    if sub is None:
        raise TokenError("Token missing subject")
    return int(sub)


def issue_pair(user_id: int) -> dict[str, str]:
    return {
        "access_token": issue_access(user_id),
        "refresh_token": issue_refresh(user_id),
        "token_type": "bearer",
    }
