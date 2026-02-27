"""
Test fixtures for the payments service.
Uses a real PostgreSQL test database (function-scoped: drop/create on each test).
Mocks all Ziina HTTP calls.
"""

import asyncio
from collections.abc import AsyncGenerator, Generator
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app

TEST_DATABASE_URL = "postgresql+asyncpg://postgres:password@localhost:5432/padelbook_test"


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        # Create dependent tables that payments references (users, courts, bookings)
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                telegram_id BIGINT UNIQUE NOT NULL,
                username VARCHAR(64),
                first_name VARCHAR(128) NOT NULL,
                last_name VARCHAR(128),
                photo_url VARCHAR(512),
                level VARCHAR(4) NOT NULL DEFAULT 'C',
                role VARCHAR(20) NOT NULL DEFAULT 'user',
                organizer_approved BOOLEAN NOT NULL DEFAULT FALSE,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                games_count INTEGER NOT NULL DEFAULT 0,
                wins_count INTEGER NOT NULL DEFAULT 0,
                rating FLOAT NOT NULL DEFAULT 5.0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS courts (
                id SERIAL PRIMARY KEY,
                name VARCHAR(128) NOT NULL,
                description TEXT,
                maps_url VARCHAR(512),
                court_type VARCHAR(32) NOT NULL DEFAULT 'indoor',
                surface VARCHAR(64) NOT NULL DEFAULT 'artificial_grass',
                price_per_hour FLOAT NOT NULL,
                currency VARCHAR(8) NOT NULL DEFAULT 'AED',
                capacity INTEGER NOT NULL DEFAULT 4,
                rating FLOAT NOT NULL DEFAULT 5.0,
                reviews_count INTEGER NOT NULL DEFAULT 0,
                amenities TEXT[] NOT NULL DEFAULT '{}',
                image_url VARCHAR(512),
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                open_time VARCHAR(5) NOT NULL DEFAULT '08:00',
                close_time VARCHAR(5) NOT NULL DEFAULT '22:00',
                slot_duration INTEGER NOT NULL DEFAULT 60,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS bookings (
                id SERIAL PRIMARY KEY,
                code VARCHAR(16) UNIQUE NOT NULL,
                court_id INTEGER NOT NULL REFERENCES courts(id),
                organizer_id INTEGER NOT NULL REFERENCES users(id),
                date DATE NOT NULL,
                start_time TIME NOT NULL,
                end_time TIME NOT NULL,
                duration_hours INTEGER NOT NULL DEFAULT 1,
                status VARCHAR(16) NOT NULL DEFAULT 'pending',
                total_price FLOAT NOT NULL,
                currency VARCHAR(8) NOT NULL DEFAULT 'AED',
                payment_method VARCHAR(32),
                payment_id VARCHAR(128),
                reminder_sent BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("DROP TABLE IF EXISTS bookings CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS courts CASCADE"))
        await conn.execute(text("DROP TABLE IF EXISTS users CASCADE"))
        await conn.execute(text("DROP TYPE IF EXISTS paymentstatus CASCADE"))
        await conn.execute(text("DROP TYPE IF EXISTS transactiontype CASCADE"))
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture
async def seed_data(db_session: AsyncSession):
    """Insert a test user, court, and pending booking."""
    await db_session.execute(text(
        "INSERT INTO users (id, telegram_id, first_name) VALUES (1, 150148208, 'Test User')"
    ))
    await db_session.execute(text(
        "INSERT INTO courts (id, name, price_per_hour) VALUES (1, 'Test Court', 150.0)"
    ))
    await db_session.execute(text(
        "INSERT INTO bookings (id, code, court_id, organizer_id, date, start_time, end_time, "
        "total_price, status) VALUES "
        "(1, 'PDB-TEST', 1, 1, '2026-03-01', '10:00', '11:00', 150.0, 'pending')"
    ))
    await db_session.commit()
    return {"user_id": 1, "telegram_id": 150148208, "booking_id": 1}


MOCK_INTENT = {
    "id": "test-intent-001",
    "account_id": "acc-001",
    "amount": 15000,
    "tip_amount": 0,
    "currency_code": "AED",
    "status": "requires_payment_instrument",
    "redirect_url": "https://pay.ziina.com/payment_intent/test-intent-001",
    "operation_id": "test-intent-001",
    "created_at": "1772222933723",
}


@pytest.fixture
def mock_ziina():
    """Mock all Ziina API calls."""
    with patch("app.services.ziina.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)
        yield mock_client


def _override_db(db_engine):
    """Create a dependency override for get_db using the test engine."""
    session_factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    return _get_test_db


@pytest_asyncio.fixture
async def client(db_engine, seed_data) -> AsyncGenerator[AsyncClient, None]:
    app.dependency_overrides[get_db] = _override_db(db_engine)
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
