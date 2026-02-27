import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import payments, wallet

logging.basicConfig(level=settings.log_level.upper())
logger = logging.getLogger(__name__)

app = FastAPI(
    title="PadelBook Payments",
    version="1.0.0",
    docs_url="/docs" if settings.environment == "development" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(payments.router, prefix="/api/v1/payments", tags=["payments"])
app.include_router(wallet.router, prefix="/api/v1/wallet", tags=["wallet"])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "padelbook-payments"}


@app.get("/health/ready")
async def health_ready() -> dict:
    """
    Deep health check: verifies DB connection + Ziina API key.
    Returns 200 only if both are operational. Used by post-deploy smoke tests.
    """
    checks: dict[str, str] = {}

    # 1. Database
    try:
        from app.database import AsyncSessionFactory
        from sqlalchemy import text
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {e}"
        logger.error("Health check DB failed: %s", e)

    # 2. Ziina API (lightweight account check)
    try:
        import httpx
        from app.services.ziina import ziina_client
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{ziina_client.base_url}/account",
                headers=ziina_client._headers(),
            )
        if resp.status_code < 400:
            checks["ziina"] = "ok"
        else:
            checks["ziina"] = f"error: HTTP {resp.status_code}"
            logger.error("Health check Ziina failed: %s", resp.status_code)
    except Exception as e:
        checks["ziina"] = f"error: {e}"
        logger.error("Health check Ziina failed: %s", e)

    all_ok = all(v == "ok" for v in checks.values())
    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=200 if all_ok else 503,
        content={"status": "ok" if all_ok else "degraded", "checks": checks},
    )
