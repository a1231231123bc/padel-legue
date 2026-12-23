from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.applications import Starlette
from starlette.routing import Route

from app import scheduler
from app.config import settings
from app.domains.accounting import auth as accounting_auth
from app.domains.accounting import games as accounting_games
from app.domains.accounting import router as accounting
from app.domains.accounting import stats as accounting_stats
from app.domains.assistant import router as assistant
from app.domains.journal import router as journal
from app.domains.journal.http import bot_origin, keep_refusals
from app.domains.payments.routers import payments as payments_router
from app.domains.payments.routers import wallet as wallet_router
from app.logging_setup import configure_logging, get_logger
from app.middleware import RequestContextMiddleware
from app.routers import (
    admin,
    admin_tools,
    announcement_images,
    bookings,
    courts,
    internal,
    notifications,
    rules,
    tournaments,
    users,
)
from app.sentry import init_sentry

# Sentry must be inited before configure_logging so the LoggingIntegration
# wraps the same logging tree we configure.
init_sentry()
configure_logging()
logger = get_logger(__name__)


def _build_mcp() -> Starlette | None:
    """MCP server for admins' AI assistants; off unless MCP_ENABLED is set."""
    if not settings.mcp_ready:
        if settings.mcp_enabled:
            logger.warning("MCP_ENABLED is set but WEBAPP_URL is not: MCP server is off")
        return None
    from app.domains.assistant.server import build_app

    return build_app()


mcp_app = _build_mcp()


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    if off := [a.title for a in settings.ziina_accounts if a.api_key and a not in settings.ziina_ready]:
        logger.error(
            "Card payments are OFF for %s: the key is set, but on a live server "
            "its webhook secret and ZIINA_TEST_MODE=false are needed too", ", ".join(off),
        )
    scheduler.start()
    try:
        if mcp_app is None:
            yield
        else:
            async with mcp_app.router.lifespan_context(mcp_app):
                yield
    finally:
        await scheduler.stop()


app = FastAPI(
    title="PadelBook API",
    version="1.0.0",
    docs_url="/docs" if settings.environment == "development" else None,
    redoc_url=None,
    lifespan=_lifespan,
)

keep_refusals(app)

# Middleware order matters: outermost runs first on the request, last on the
# response. RequestContextMiddleware wraps everything so logs from CORS or
# other middleware also carry request_id.
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Permissive CORS just for the /admin-tools/* paths — the X-Admin-Secret header
# is the auth boundary, so origin doesn't matter (separately deployed SPA).
class _AdminToolsCORS:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if not path.startswith("/api/v1/admin-tools"):
            return await self.app(scope, receive, send)

        # Preflight
        if scope.get("method") == "OPTIONS":
            await send({
                "type": "http.response.start",
                "status": 204,
                "headers": [
                    (b"access-control-allow-origin", b"*"),
                    (b"access-control-allow-methods", b"GET, POST, PUT, PATCH, DELETE, OPTIONS"),
                    (b"access-control-allow-headers", b"X-Admin-Secret, Content-Type"),
                    (b"access-control-max-age", b"86400"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return

        async def send_with_cors(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"access-control-allow-origin", b"*"))
                headers.append((b"access-control-expose-headers", b"X-Request-ID"))
                message["headers"] = headers
            await send(message)

        return await self.app(scope, receive, send_with_cors)


app.add_middleware(_AdminToolsCORS)

app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(courts.router, prefix="/api/v1/courts", tags=["courts"])
app.include_router(bookings.router, prefix="/api/v1/bookings", tags=["bookings"])
app.include_router(tournaments.router, prefix="/api/v1/tournaments", tags=["tournaments"])
app.include_router(
    announcement_images.router, prefix="/api/v1/announcement-images", tags=["tournaments"]
)
app.include_router(rules.router, prefix="/api/v1/rules", tags=["rules"])
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["notifications"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(
    internal.router, prefix="/api/v1/internal", tags=["internal"],
    dependencies=[Depends(bot_origin)],
)
app.include_router(
    journal.bot_router, prefix="/api/v1/internal/journal", tags=["internal"]
)
app.include_router(admin_tools.router, prefix="/api/v1/admin-tools", tags=["admin-tools"])
# Payments domain (merged from former apps/payments service in 2026-05)
app.include_router(payments_router.router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(wallet_router.router, prefix="/api/v1/wallet", tags=["wallet"])

# Browser accounting for admins (session cookie or Telegram initData)
app.include_router(accounting_auth.router, prefix="/api/v1/accounting/auth", tags=["accounting"])
app.include_router(
    accounting_auth.bot_router, prefix="/api/v1/internal", tags=["internal"],
    dependencies=[Depends(bot_origin)],
)
app.include_router(accounting_games.router, prefix="/api/v1/accounting/games", tags=["accounting"])
app.include_router(accounting.router, prefix="/api/v1/accounting", tags=["accounting"])
app.include_router(journal.router, prefix="/api/v1/accounting/journal", tags=["accounting"])
app.include_router(accounting_stats.router, prefix="/api/v1/accounting", tags=["accounting"])
app.include_router(
    assistant.router, prefix="/api/v1/accounting/assistant", tags=["assistant"]
)
if mcp_app is not None:
    # /mcp, /authorize, /token, /register, /revoke and /.well-known/oauth-*
    app.router.routes.extend(
        Route(r.path, endpoint=mcp_app) for r in mcp_app.routes if isinstance(r, Route)
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "padelbook-api"}
