#!/usr/bin/env python3
"""Remove known mock/seed data from production-like database."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

MOCK_TELEGRAM_IDS = [12345, 22222, 33333, 44444]
MOCK_BOOKING_CODES = ["PDB-4821", "PDB-5102", "PDB-3301"]
MOCK_TOURNAMENT_TITLES = [
    "Весенний кубок JBR 2026",
    "Dubai Padel Open",
    "Marina Padel League",
    "DIFC Invitational",
    "Зимний турнир Arena Dubai",
    "JLT Padel Fest 2026",
]


def _normalize_db_url(db_url: str) -> str:
    if db_url.startswith("postgresql://"):
        return db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return db_url


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Cleanup mock seed data from DB")
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL", ""),
        help="PostgreSQL URL (or set DATABASE_URL env var)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Execute deletion without interactive confirmation",
    )
    return parser.parse_args()


async def cleanup(db_url: str) -> None:
    engine = create_async_engine(_normalize_db_url(db_url), pool_pre_ping=True)

    async with engine.begin() as conn:
        existing_tables_result = await conn.execute(
            text(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                """
            )
        )
        existing_tables = {row[0] for row in existing_tables_result.fetchall()}

        user_ids_result = await conn.execute(
            text("SELECT id FROM users WHERE telegram_id = ANY(:tg_ids)"),
            {"tg_ids": MOCK_TELEGRAM_IDS},
        )
        mock_user_ids = [row[0] for row in user_ids_result.fetchall()]

        court_ids_result = await conn.execute(
            text(
                """
                SELECT id
                FROM courts
                WHERE name LIKE 'Корт %'
                """
            )
        )
        mock_court_ids = [row[0] for row in court_ids_result.fetchall()]

        booking_ids_result = await conn.execute(
            text(
                """
                SELECT id
                FROM bookings
                WHERE code = ANY(:codes)
                   OR organizer_id = ANY(:user_ids)
                   OR court_id = ANY(:court_ids)
                """
            ),
            {
                "codes": MOCK_BOOKING_CODES,
                "user_ids": mock_user_ids or [-1],
                "court_ids": mock_court_ids or [-1],
            },
        )
        mock_booking_ids = [row[0] for row in booking_ids_result.fetchall()]

        mock_tournament_ids: list[int] = []
        if "tournaments" in existing_tables:
            tournament_ids_result = await conn.execute(
                text(
                    """
                    SELECT id
                    FROM tournaments
                    WHERE title = ANY(:titles)
                       OR organizer_id = ANY(:user_ids)
                    """
                ),
                {
                    "titles": MOCK_TOURNAMENT_TITLES,
                    "user_ids": mock_user_ids or [-1],
                },
            )
            mock_tournament_ids = [row[0] for row in tournament_ids_result.fetchall()]

        counters: dict[str, int] = {}

        def ids_or_dummy(values: list[int]) -> list[int]:
            return values if values else [-1]

        result = await conn.execute(
            text("DELETE FROM booking_players WHERE booking_id = ANY(:ids) OR user_id = ANY(:user_ids)"),
            {"ids": ids_or_dummy(mock_booking_ids), "user_ids": ids_or_dummy(mock_user_ids)},
        )
        counters["booking_players"] = result.rowcount or 0

        if "tournament_courts" in existing_tables:
            result = await conn.execute(
                text("DELETE FROM tournament_courts WHERE tournament_id = ANY(:ids) OR booking_id = ANY(:booking_ids)"),
                {
                    "ids": ids_or_dummy(mock_tournament_ids),
                    "booking_ids": ids_or_dummy(mock_booking_ids),
                },
            )
            counters["tournament_courts"] = result.rowcount or 0

        if "tournament_participants" in existing_tables:
            result = await conn.execute(
                text(
                    """
                    DELETE FROM tournament_participants
                    WHERE tournament_id = ANY(:tournament_ids)
                       OR user_id = ANY(:user_ids)
                       OR partner_id = ANY(:user_ids)
                    """
                ),
                {
                    "tournament_ids": ids_or_dummy(mock_tournament_ids),
                    "user_ids": ids_or_dummy(mock_user_ids),
                },
            )
            counters["tournament_participants"] = result.rowcount or 0

        if "tournament_matches" in existing_tables:
            result = await conn.execute(
                text(
                    """
                    DELETE FROM tournament_matches
                    WHERE tournament_id = ANY(:tournament_ids)
                       OR court_id = ANY(:court_ids)
                       OR team1_player1_id = ANY(:user_ids)
                       OR team1_player2_id = ANY(:user_ids)
                       OR team2_player1_id = ANY(:user_ids)
                       OR team2_player2_id = ANY(:user_ids)
                       OR submitted_by_id = ANY(:user_ids)
                    """
                ),
                {
                    "tournament_ids": ids_or_dummy(mock_tournament_ids),
                    "court_ids": ids_or_dummy(mock_court_ids),
                    "user_ids": ids_or_dummy(mock_user_ids),
                },
            )
            counters["tournament_matches"] = result.rowcount or 0

        if "tournaments" in existing_tables:
            result = await conn.execute(
                text("DELETE FROM tournaments WHERE id = ANY(:ids)"),
                {"ids": ids_or_dummy(mock_tournament_ids)},
            )
            counters["tournaments"] = result.rowcount or 0

        result = await conn.execute(
            text("DELETE FROM bookings WHERE id = ANY(:ids)"),
            {"ids": ids_or_dummy(mock_booking_ids)},
        )
        counters["bookings"] = result.rowcount or 0

        result = await conn.execute(
            text("DELETE FROM courts WHERE id = ANY(:ids)"),
            {"ids": ids_or_dummy(mock_court_ids)},
        )
        counters["courts"] = result.rowcount or 0

        result = await conn.execute(
            text("DELETE FROM users WHERE id = ANY(:ids)"),
            {"ids": ids_or_dummy(mock_user_ids)},
        )
        counters["users"] = result.rowcount or 0

    await engine.dispose()

    print("Cleanup completed:")
    for table, count in counters.items():
        print(f"  {table}: {count}")


def main() -> int:
    args = parse_args()
    if not args.database_url:
        raise RuntimeError("DATABASE_URL is required (argument or env var).")

    if not args.yes:
        print("About to delete known mock/seed records from DB.")
        response = input("Type 'yes' to continue: ").strip().lower()
        if response != "yes":
            print("Cancelled.")
            return 1

    asyncio.run(cleanup(args.database_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
