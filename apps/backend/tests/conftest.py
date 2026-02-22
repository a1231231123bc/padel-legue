"""
Shared pytest fixtures for integration tests.

Uses a real PostgreSQL database (test schema) so that all PG-specific types
(ARRAY, custom ENUMs) work correctly.  The test DB URL comes from the
TEST_DATABASE_URL environment variable (or falls back to DATABASE_URL with
the database replaced by "padelbook_test").

Fixtures:
  engine       — async engine pointing at test DB (session-scoped)
  db           — clean AsyncSession per test function (rolls back after each)
  client       — httpx.AsyncClient wired to the FastAPI app with DB override
  auth_headers — helper that returns {"X-Init-Data": "dev:<tg_id>"}
"""

import os
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.database import Base
from app.main import app
from app.dependencies import get_current_user
from app.database import get_db


# ── Test DB URL ───────────────────────────────────────────────────────────────

def _test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("Set TEST_DATABASE_URL or DATABASE_URL env var for tests")
    # Replace database name with padelbook_test when using the main URL
    if "TEST_DATABASE_URL" not in os.environ:
        # swap last path segment
        parts = url.rsplit("/", 1)
        url = parts[0] + "/padelbook_test"
    return url


# ── Engine (session-scoped — created once per test session) ───────────────────

@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    url = _test_db_url()
    eng = create_async_engine(url, echo=False)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


# ── Session factory (session-scoped) ─────────────────────────────────────────

@pytest_asyncio.fixture(scope="session")
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ── Per-test DB session (rolls back after each test) ─────────────────────────

@pytest_asyncio.fixture
async def db(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """
    Each test gets its own connection with a savepoint so we can roll back
    at the end — keeping the schema intact between tests.
    """
    async with engine.connect() as conn:
        await conn.begin()
        await conn.begin_nested()   # SAVEPOINT
        session = AsyncSession(bind=conn, expire_on_commit=False)
        try:
            yield session
        finally:
            await session.close()
            await conn.rollback()


# ── httpx client wired to FastAPI with DB override ───────────────────────────

@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        yield db

    app.dependency_overrides[get_db] = _override_db
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


# ── Auth header helpers ───────────────────────────────────────────────────────

def auth(tg_id: int = 12345) -> dict[str, str]:
    """Return X-Init-Data header for dev auth bypass."""
    return {"X-Init-Data": f"dev:{tg_id}"}


# ── Shared data fixtures ──────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def court(db: AsyncSession):
    """Insert a single test court into the DB."""
    from app.models.court import Court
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
    await db.flush()
    await db.refresh(c)
    return c
