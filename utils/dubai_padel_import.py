#!/usr/bin/env python3
"""Import collected Dubai courts JSON into PostgreSQL courts table."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


def _normalize_db_url(db_url: str) -> str:
    if db_url.startswith("postgresql://"):
        return db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return db_url


def _name_key(name: str) -> str:
    return " ".join(name.strip().lower().split())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import Dubai courts into DB")
    parser.add_argument(
        "--input",
        default="utils/data/dubai_padel_courts.json",
        help="Path to JSON produced by dubai_padel_collect.py",
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL", ""),
        help="PostgreSQL URL (or set DATABASE_URL env var)",
    )
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="Update existing courts if name matches",
    )
    return parser.parse_args()


async def run_import(input_path: Path, db_url: str, update_existing: bool) -> None:
    rows: list[dict[str, Any]] = json.loads(input_path.read_text(encoding="utf-8"))
    if not rows:
        print("Input file is empty, nothing to import.")
        return

    engine = create_async_engine(_normalize_db_url(db_url), pool_pre_ping=True)
    inserted = 0
    updated = 0

    async with engine.begin() as conn:
        result = await conn.execute(text("SELECT id, name FROM courts"))
        existing = { _name_key(name): court_id for court_id, name in result.fetchall() }

        for row in rows:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            key = _name_key(name)
            court_id = existing.get(key)

            payload = {
                "name": name[:128],
                "description": (row.get("description") or None),
                "court_type": row.get("court_type") or "outdoor",
                "surface": row.get("surface") or "artificial_grass",
                "price_per_hour": float(row.get("price_per_hour") or 180.0),
                "currency": row.get("currency") or "AED",
                "capacity": int(row.get("capacity") or 4),
                "rating": float(row.get("rating") or 4.5),
                "reviews_count": int(row.get("reviews_count") or 0),
                "amenities": row.get("amenities") or ["parking"],
                "image_url": row.get("image_url"),
                "is_active": bool(row.get("is_active", True)),
                "open_time": row.get("open_time") or "08:00",
                "close_time": row.get("close_time") or "23:00",
                "slot_duration": int(row.get("slot_duration") or 60),
            }

            if court_id and update_existing:
                await conn.execute(
                    text(
                        """
                        UPDATE courts
                        SET description = :description,
                            court_type = :court_type,
                            surface = :surface,
                            price_per_hour = :price_per_hour,
                            currency = :currency,
                            capacity = :capacity,
                            rating = :rating,
                            reviews_count = :reviews_count,
                            amenities = :amenities,
                            image_url = :image_url,
                            is_active = :is_active,
                            open_time = :open_time,
                            close_time = :close_time,
                            slot_duration = :slot_duration
                        WHERE id = :court_id
                        """
                    ),
                    {**payload, "court_id": court_id},
                )
                updated += 1
                continue

            if court_id:
                continue

            await conn.execute(
                text(
                    """
                    INSERT INTO courts (
                        name, description, court_type, surface, price_per_hour,
                        currency, capacity, rating, reviews_count, amenities, image_url,
                        is_active, open_time, close_time, slot_duration
                    ) VALUES (
                        :name, :description, :court_type, :surface, :price_per_hour,
                        :currency, :capacity, :rating, :reviews_count, :amenities, :image_url,
                        :is_active, :open_time, :close_time, :slot_duration
                    )
                    """
                ),
                payload,
            )
            inserted += 1
            existing[key] = -1

    await engine.dispose()
    print(f"Imported: inserted={inserted}, updated={updated}, total_input={len(rows)}")


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input not found: {input_path}")
    if not args.database_url:
        raise RuntimeError("DATABASE_URL is required (argument or env var).")

    asyncio.run(
        run_import(
            input_path=input_path,
            db_url=args.database_url,
            update_existing=args.update_existing,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
