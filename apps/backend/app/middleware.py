"""HTTP middleware: request_id propagation + access logging."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.domains.journal.http import journal_request, new_origin, read_body
from app.domains.journal.origin import current_origin
from app.i18n import DEFAULT_LANG, current_lang, normalize_lang
from app.logging_setup import request_id_var

logger = structlog.get_logger("http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Generate or propagate ``X-Request-ID`` and bind it to the log context.

    Effects:
      * Every log line emitted during the request gets ``request_id``.
      * Response includes ``X-Request-ID`` header (so the user can quote it
        in support tickets and we can find their exact request).
      * One ``http.request`` log line per request with method, path, status, ms.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        # Language of error texts: the app and the bot send X-Lang.
        current_lang.set(normalize_lang(request.headers.get("x-lang")) or DEFAULT_LANG)
        # Who and what for the journal; filled in while the request is handled.
        origin = new_origin(request, rid)
        current_origin.set(origin)
        body = await read_body(request)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
            logger.info(
                "http.request",
                method=request.method,
                path=request.url.path,
                status=status,
                duration_ms=elapsed_ms,
                client=request.client.host if request.client else None,
            )
            await journal_request(request, origin, status, body)
            request_id_var.reset(token)
