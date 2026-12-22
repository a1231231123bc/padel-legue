"""Tournament wall-clock helpers.

Tournaments store their date and start time as plain strings in the local
time of the venue; ``settings.tournament_timezone`` says which zone that is.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import settings


def tournament_tz() -> ZoneInfo:
    try:
        return ZoneInfo(settings.tournament_timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def tournament_start_utc(date: str | None, start_time: str | None) -> datetime | None:
    """Planned start as an aware UTC datetime, ``None`` if it can't be parsed."""
    if not date or not start_time:
        return None
    try:
        naive = datetime.fromisoformat(f"{date}T{start_time}")
    except (ValueError, TypeError):
        return None
    if naive.tzinfo is None:
        naive = naive.replace(tzinfo=tournament_tz())
    return naive.astimezone(UTC)
