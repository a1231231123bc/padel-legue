"""Tiny helpers shared by format strategies."""

from __future__ import annotations


def parse_start_minutes(start_time: str) -> int:
    h, m, *_ = (int(x) for x in start_time.split(":"))
    return h * 60 + m


def fmt_clock(total_min: int) -> str:
    t_h = (total_min // 60) % 24
    t_m = total_min % 60
    return f"{t_h:02d}:{t_m:02d}:00"
