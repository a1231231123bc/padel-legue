"""Ties the journal to HTTP requests."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException
from starlette.responses import Response

from app.config import settings
from app.database import get_db
from app.domains.journal.origin import _MARK, Origin, _settings, current_origin
from app.domains.journal.record import record_request, user_by_telegram

API = "/api/v1"
MAX_BODY = 32_000
# Their bodies hold login codes and one-time links.
_NO_BODY = ("/internal/web-login", "/accounting/auth", "/accounting/assistant")
# Not actions: the bot's own feed for the journal, marking notifications as read.
_SKIP = ("/internal/journal", "/notifications")


def _source(path: str) -> str:
    if path.startswith("/internal"):
        return "bot"
    if path.startswith("/accounting"):
        return "site"
    if path.startswith("/payments/webhook"):
        return "payment"
    return "app"


def new_origin(request: Request, request_id: str) -> Origin:
    path = request.url.path.removeprefix(API)
    # The header may come from outside and be of any length.
    return Origin(_source(path), request_id[:64], known=path.startswith("/payments/webhook"))


async def read_body(request: Request) -> Any:
    """The JSON of an action, if it is small and holds no secrets."""
    path = request.url.path
    if (
        request.method == "GET"
        or not path.startswith(API)
        or path.removeprefix(API).startswith((*_NO_BODY, *_SKIP))
        or "json" not in request.headers.get("content-type", "")
        or not request.headers.get("content-length", "").isdigit()
        or int(request.headers["content-length"]) > MAX_BODY
    ):
        return None
    try:
        return json.loads(await request.body())
    except ValueError:
        return None


async def journal_request(request: Request, origin: Origin, status: int, body: Any) -> None:
    path = request.url.path.removeprefix(API)
    if (
        request.method in ("GET", "HEAD", "OPTIONS")
        or not request.url.path.startswith(API)
        or path.startswith(_SKIP)
        or not origin.known
        # Anybody can post to the webhook: only what Ziina has signed counts.
        or (origin.source == "payment" and status in (400, 401, 403, 404))
    ):
        return
    await record_request(origin, status, {
        "method": request.method, "path": path, "body": body, "refusal": origin.refusal,
        "telegram_id": origin.telegram_id,
    })


async def bot_origin(
    request: Request,
    x_bot_secret: str | None = Header(None, alias="X-Bot-Secret"),
    db: AsyncSession = Depends(get_db),
) -> None:
    """The bot passes on whose tap it is in ``telegram_id``. The secret is checked by the routes."""
    origin = current_origin.get()
    if origin is None or not settings.bot_secret or not hmac.compare_digest(
        (x_bot_secret or "").encode(), settings.bot_secret.encode()
    ):
        return
    origin.known = True
    if request.method == "GET":
        return
    try:
        body = await request.json()
    except ValueError:
        return
    telegram_id = body.get("telegram_id") if isinstance(body, dict) else None
    if isinstance(telegram_id, int):
        origin.telegram_id = telegram_id
        origin.actor_id = await user_by_telegram(db, telegram_id)
        await db.execute(_MARK, _settings(origin))


def _refused(reason: str) -> None:
    if origin := current_origin.get():
        origin.refusal = reason[:500]


def keep_refusals(app: FastAPI) -> None:
    """Answers stay the same, only the reason is also kept for the journal."""

    @app.exception_handler(HTTPException)
    async def _http(request: Request, exc: HTTPException) -> Response:
        _refused(str(exc.detail))
        return await http_exception_handler(request, exc)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> Response:
        _refused("; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors()))
        return await request_validation_exception_handler(request, exc)
