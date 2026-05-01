"""Test fixtures for the payments service.

Requires a PostgreSQL test DB pointed at by ``TEST_DATABASE_URL`` because
``with_for_update`` semantics matter. CI provides this via a service container.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.models  # noqa: F401  — register ORM tables on Base.metadata
from app.database import Base


def _test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "TEST_DATABASE_URL is required (PostgreSQL — wallet locking tests "
            "need real FOR UPDATE semantics)."
        )
    return url


@pytest_asyncio.fixture(scope="function")
async def engine() -> AsyncIterator:
    eng = create_async_engine(_test_db_url(), pool_pre_ping=True)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield eng
    finally:
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db(session_factory) -> AsyncIterator[AsyncSession]:
    async with session_factory() as s:
        yield s
