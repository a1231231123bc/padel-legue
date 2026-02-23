"""
Shared pytest fixtures for integration tests.

Uses a real PostgreSQL database so that all PG-specific types
(ARRAY, custom ENUMs) work correctly.  The test DB URL comes from the
TEST_DATABASE_URL environment variable (or falls back to DATABASE_URL with
the database replaced by "padelbook_test").

Fixtures:
  db       — clean AsyncSession per test (tables truncated before each test)
  client   — httpx.AsyncClient wired to the FastAPI app with DB override
  auth()   — helper that returns {"X-Init-Data": "dev:<tg_id>"}
"""

import os
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.database import Base, get_db
from app.main import app


# ── Test DB URL ───────────────────────────────────────────────────────────────

def _test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("Set TEST_DATABASE_URL or DATABASE_URL env var for tests")
    if "TEST_DATABASE_URL" not in os.environ:
        parts = url.rsplit("/", 1)
        url = parts[0] + "/padelbook_test"
    return url


# ── Tables to truncate between tests ─────────────────────────────────────────

_TRUNCATE_TABLES = [
    "tournament_matches",
    "tournament_participants",
    "tournaments",
    "booking_players",
    "bookings",
    "courts",
    "users",
]

_TRUNCATE_SQL = (
    "TRUNCATE " + ", ".join(_TRUNCATE_TABLES) + " RESTART IDENTITY CASCADE"
)


# ── Per-test engine + session ─────────────────────────────────────────────────
# Engine is function-scoped so it lives in the same event loop as the test.
# Tables are created once (drop_all + create_all) then truncated between tests.

@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """
    Full test stack:
      - fresh async engine (same event loop as the test)
      - schema created on first run (idempotent via drop_all/create_all)
      - all tables truncated before the test body runs
      - FastAPI dependency override so every request gets a session from this engine
    """
    engine = create_async_engine(_test_db_url(), echo=False)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async def _override_db() -> AsyncGenerator[AsyncSession, None]:
            async with factory() as session:
                yield session

        app.dependency_overrides[get_db] = _override_db
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()


# ── db fixture (for tests that need direct DB access, e.g. court fixture) ────

@pytest_asyncio.fixture
async def db(client: AsyncClient) -> AsyncGenerator[AsyncSession, None]:  # noqa: ARG001
    """Yield a session from the same engine the client uses."""
    engine = create_async_engine(_test_db_url(), echo=False)
    try:
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


# ── Auth header helper ────────────────────────────────────────────────────────

def auth(tg_id: int = 12345) -> dict[str, str]:
    """Return X-Init-Data header for dev auth bypass."""
    return {"X-Init-Data": f"dev:{tg_id}"}


# ── Shared data fixtures ──────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def court(client: AsyncClient, db: AsyncSession):
    """Insert a single test court into the DB."""
    from app.models.court import Court  # noqa: PLC0415
    c = Court(
        name="Test Court",
        court_type="indoor",
        surface="artificial_grass",
        price_per_hour=100.0,
        currency="AED",
        capacity=4,
        open_time="08:00",
        close_time="22:00",
        slot_duration=60,
        amenities=[],
        is_active=True,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c
