"""Pytest fixtures for backend tests.

Tests assume PostgreSQL because the critical concurrency fixes rely on
``FOR UPDATE`` / ``FOR UPDATE SKIP LOCKED`` semantics that SQLite doesn't
support. CI uses a Postgres service container; locally:

    docker run -d --rm -p 5433:5432 \\
        -e POSTGRES_PASSWORD=test -e POSTGRES_DB=padelbook_test \\
        postgres:16-alpine
    export TEST_DATABASE_URL='postgresql+asyncpg://postgres:test@localhost:5433/padelbook_test'
    pytest tests/ -v
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy import Enum as SAEnum
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Importing app.models is enough to register all tables on Base.metadata.
import app.models  # noqa: F401  — registers ORM models
from app.database import Base


def _test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "TEST_DATABASE_URL is required for backend tests "
            "(must point to a PostgreSQL test database)."
        )
    return url


def _named_enums() -> list[SAEnum]:
    """PostgreSQL enum types declared with ``create_type=False``.

    In production they are created by Alembic migrations, so
    ``Base.metadata.create_all`` skips them and every table that uses one
    fails with ``type "..." does not exist``. Tests create them explicitly.
    """
    seen: dict[str, SAEnum] = {}
    for table in Base.metadata.tables.values():
        for column in table.columns:
            col_type = column.type
            if isinstance(col_type, SAEnum) and col_type.name:
                seen.setdefault(col_type.name, col_type)
    return list(seen.values())


def _create_named_enums(conn) -> None:
    for enum in _named_enums():
        values = ", ".join("'" + v.replace("'", "''") + "'" for v in enum.enums)
        conn.execute(text(f'CREATE TYPE "{enum.name}" AS ENUM ({values})'))


def _drop_named_enums(conn) -> None:
    for enum in _named_enums():
        conn.execute(text(f'DROP TYPE IF EXISTS "{enum.name}" CASCADE'))


@pytest_asyncio.fixture(scope="function")
async def engine() -> AsyncIterator:
    """Function-scoped engine: drop_all + create_all per test for full isolation."""
    eng = create_async_engine(_test_db_url(), pool_pre_ping=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(_drop_named_enums)
        await conn.run_sync(_create_named_enums)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield eng
    finally:
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(_drop_named_enums)
        await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    """Session maker tied to the test engine."""
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db(session_factory) -> AsyncIterator[AsyncSession]:
    """Single session for tests that don't need parallelism."""
    async with session_factory() as s:
        yield s


@pytest_asyncio.fixture
async def make_user(db):
    """Factory: create a User in the DB and return it."""
    from app.models.user import User

    async def _make(**overrides) -> User:
        defaults = dict(
            telegram_id=overrides.pop("telegram_id", None) or _next_tg_id(),
            first_name=overrides.pop("first_name", "Test"),
            last_name=overrides.pop("last_name", None),
            level="C",
            role="user",
        )
        defaults.update(overrides)
        user = User(**defaults)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

    return _make


_TG_COUNTER = {"i": 1_000_000}


def _next_tg_id() -> int:
    _TG_COUNTER["i"] += 1
    return _TG_COUNTER["i"]


@pytest_asyncio.fixture
async def api(engine, session_factory, monkeypatch) -> AsyncIterator:
    """HTTP client against the real FastAPI app, wired to the test database.

    Requests authenticate like the local dev app: ``X-Init-Data: dev:<tg_id>``
    (see ``as_user``). The default league row is created because every
    tournament request resolves it.
    """
    import httpx

    from app.config import settings
    from app.database import get_db
    from app.domains.leagues.models.league import League
    from app.domains.leagues.services.tenant import DEFAULT_LEAGUE_SLUG
    from app.main import app

    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "bot_token", "")

    async with session_factory() as s:
        s.add(League(slug=DEFAULT_LEAGUE_SLUG, name="PadelBook", status="active", is_public=True))
        await s.commit()

    async def _get_db():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _get_db
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


def as_user(user) -> dict[str, str]:
    """Auth header for a user created with ``make_user``."""
    return {"X-Init-Data": f"dev:{user.telegram_id}"}
