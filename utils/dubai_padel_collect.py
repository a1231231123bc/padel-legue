#!/usr/bin/env python3
"""Collect Dubai padel courts from OpenStreetMap (Overpass API)."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

OVERPASS_DEFAULT = "https://overpass-api.de/api/interpreter"
NOMINATIM_DEFAULT = "https://nominatim.openstreetmap.org/search"


@dataclass
class RawCourt:
    source_id: str
    name: str
    address: str | None
    latitude: float
    longitude: float
    website: str | None
    phone: str | None
    opening_hours: str | None
    raw_tags: dict[str, Any]


def _normalize_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _guess_court_type(name: str, tags: dict[str, Any]) -> str:
    text = f"{name} {tags.get('description', '')}".lower()
    indoor_markers = ("indoor", "covered", "inside", "в помещении", "крыт")
    return "indoor" if any(m in text for m in indoor_markers) else "outdoor"


def _build_address(tags: dict[str, Any]) -> str | None:
    parts = [
        tags.get("addr:street"),
        tags.get("addr:housenumber"),
        tags.get("addr:district"),
        tags.get("addr:city"),
    ]
    address = ", ".join([p for p in parts if p])
    return address or tags.get("address")


def _build_query() -> str:
    # Pull explicit padel sports objects and sports centres with "padel" in name.
    # Uses both administrative area and Dubai bbox to improve recall.
    return """
[out:json][timeout:180];
(
  area["name"="Dubai"]["boundary"="administrative"];
  area["name:en"="Dubai"]["boundary"="administrative"];
)->.searchArea;
(
  nwr["sport"="padel"](area.searchArea);
  nwr["leisure"="sports_centre"]["name"~"padel",i](area.searchArea);
  nwr["name"~"padel",i](area.searchArea);
  nwr["sport"="padel"](24.89,54.96,25.40,55.56);
  nwr["leisure"="sports_centre"]["name"~"padel",i](24.89,54.96,25.40,55.56);
  nwr["name"~"padel",i](24.89,54.96,25.40,55.56);
);
out center tags;
""".strip()


def _fetch_overpass(query: str, overpass_url: str, retries: int = 3) -> dict[str, Any]:
    body = urlencode({"data": query}).encode("utf-8")
    req = Request(overpass_url, data=body, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded; charset=utf-8")
    req.add_header("User-Agent", "padel-collector/1.0")

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urlopen(req, timeout=120) as resp:  # nosec B310 - expected external API call
                return json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as err:
            last_error = err
            if attempt < retries:
                time.sleep(attempt * 2)
    raise RuntimeError(f"Overpass request failed after {retries} attempts: {last_error}")


def _fetch_nominatim(nominatim_url: str, retries: int = 3) -> list[dict[str, Any]]:
    params = {
        "q": "padel dubai",
        "format": "jsonv2",
        "addressdetails": 1,
        "limit": 200,
    }
    url = f"{nominatim_url}?{urlencode(params)}"
    req = Request(url, method="GET")
    req.add_header("User-Agent", "padel-collector/1.0")

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            with urlopen(req, timeout=60) as resp:  # nosec B310 - expected external API call
                return json.loads(resp.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as err:
            last_error = err
            if attempt < retries:
                time.sleep(attempt * 2)
    raise RuntimeError(f"Nominatim request failed after {retries} attempts: {last_error}")


def _parse_items(payload: dict[str, Any]) -> list[RawCourt]:
    items: list[RawCourt] = []
    for el in payload.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue

        lat = el.get("lat")
        lon = el.get("lon")
        if lat is None or lon is None:
            center = el.get("center", {})
            lat = center.get("lat")
            lon = center.get("lon")
        if lat is None or lon is None:
            continue

        source_id = f"{el.get('type', 'obj')}:{el.get('id')}"
        items.append(
            RawCourt(
                source_id=source_id,
                name=name.strip(),
                address=_build_address(tags),
                latitude=float(lat),
                longitude=float(lon),
                website=tags.get("website") or tags.get("contact:website"),
                phone=tags.get("phone") or tags.get("contact:phone"),
                opening_hours=tags.get("opening_hours"),
                raw_tags=tags,
            )
        )
    return items


def _parse_nominatim_items(payload: list[dict[str, Any]]) -> list[RawCourt]:
    items: list[RawCourt] = []
    for el in payload:
        name = (el.get("name") or "").strip()
        display_name = (el.get("display_name") or "").strip()
        if not name:
            if display_name:
                name = display_name.split(",")[0].strip()
        if not name:
            continue

        try:
            lat = float(el["lat"])
            lon = float(el["lon"])
        except (KeyError, TypeError, ValueError):
            continue

        address = display_name if display_name else None
        source_id = f"nominatim:{el.get('osm_type', 'obj')}:{el.get('osm_id', 'unknown')}"
        items.append(
            RawCourt(
                source_id=source_id,
                name=name,
                address=address,
                latitude=lat,
                longitude=lon,
                website=None,
                phone=None,
                opening_hours=None,
                raw_tags={},
            )
        )
    return items


def _dedupe(items: list[RawCourt]) -> list[RawCourt]:
    seen: set[tuple[str, int, int]] = set()
    out: list[RawCourt] = []
    for item in items:
        key = (
            _normalize_name(item.name),
            round(item.latitude * 1000),  # ~100m bucket
            round(item.longitude * 1000),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _to_import_rows(items: list[RawCourt], default_price: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        court_type = _guess_court_type(item.name, item.raw_tags)
        description_parts = []
        if item.address:
            description_parts.append(f"Address: {item.address}")
        if item.opening_hours:
            description_parts.append(f"Hours: {item.opening_hours}")
        description_parts.append(f"Source: OSM ({item.source_id})")
        description = " | ".join(description_parts)

        rows.append(
            {
                "name": item.name,
                "description": description[:1000],
                "court_type": court_type,
                "surface": "artificial_grass",
                "price_per_hour": default_price,
                "currency": "AED",
                "capacity": 4,
                "rating": 4.5,
                "reviews_count": 0,
                "amenities": ["parking"],
                "image_url": None,
                "is_active": True,
                "open_time": "08:00",
                "close_time": "23:00",
                "slot_duration": 60,
                "source_id": item.source_id,
                "source_address": item.address,
                "source_website": item.website,
                "source_phone": item.phone,
                "source_latitude": item.latitude,
                "source_longitude": item.longitude,
            }
        )
    return rows


def _write_json(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect Dubai padel courts and save normalized dataset."
    )
    parser.add_argument(
        "--json-out",
        default="utils/data/dubai_padel_courts.json",
        help="Output JSON path",
    )
    parser.add_argument(
        "--csv-out",
        default="utils/data/dubai_padel_courts.csv",
        help="Output CSV path",
    )
    parser.add_argument(
        "--default-price",
        type=float,
        default=180.0,
        help="Default price_per_hour in AED for imported rows",
    )
    parser.add_argument(
        "--overpass-url",
        default=OVERPASS_DEFAULT,
        help="Overpass interpreter endpoint",
    )
    parser.add_argument(
        "--nominatim-url",
        default=NOMINATIM_DEFAULT,
        help="Nominatim search endpoint",
    )
    parser.add_argument(
        "--provider",
        choices=("overpass", "nominatim"),
        default="overpass",
        help="Data provider",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.provider == "overpass":
        query = _build_query()
        payload = _fetch_overpass(query=query, overpass_url=args.overpass_url)
        raw_items = _parse_items(payload)
    else:
        payload = _fetch_nominatim(nominatim_url=args.nominatim_url)
        raw_items = _parse_nominatim_items(payload)
    uniq_items = _dedupe(raw_items)
    rows = _to_import_rows(uniq_items, default_price=args.default_price)

    json_out = Path(args.json_out)
    csv_out = Path(args.csv_out)
    _write_json(json_out, rows)
    _write_csv(csv_out, rows)

    print(f"Collected raw entries: {len(raw_items)}")
    print(f"After dedupe: {len(rows)}")
    print(f"JSON: {json_out}")
    print(f"CSV: {csv_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
