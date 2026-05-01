from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import scheduler
from app.config import settings
from app.domains.payments.routers import payments as payments_router
from app.domains.payments.routers import wallet as wallet_router
from app.logging_setup import configure_logging, get_logger
from app.middleware import RequestContextMiddleware
from app.routers import admin, bookings, courts, internal, notifications, tournaments, users
from app.sentry import init_sentry

# Sentry must be inited before configure_logging so the LoggingIntegration
# wraps the same logging tree we configure.
init_sentry()
configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    scheduler.start()
    try:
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

app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(courts.router, prefix="/api/v1/courts", tags=["courts"])
app.include_router(bookings.router, prefix="/api/v1/bookings", tags=["bookings"])
app.include_router(tournaments.router, prefix="/api/v1/tournaments", tags=["tournaments"])
app.include_router(notifications.router, prefix="/api/v1/notifications", tags=["notifications"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["admin"])
app.include_router(internal.router, prefix="/api/v1/internal", tags=["internal"])
# Payments domain (merged from former apps/payments service in 2026-05)
app.include_router(payments_router.router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(wallet_router.router, prefix="/api/v1/wallet", tags=["wallet"])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "padelbook-api"}
