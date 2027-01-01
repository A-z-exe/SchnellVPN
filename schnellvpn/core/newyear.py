"""Gregorian New Year season helpers (Dec 25 – Jan 31, once per season).

The desktop window uses these pure helpers to decide when to draw the
in-app snowfall and when to show the New Year greeting card. Keeping the
logic here (instead of in the UI module) makes it easy to unit-test.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional


def is_new_year_season(now: Optional[datetime] = None) -> bool:
    now = now or datetime.now()
    return (now.month == 12 and now.day >= 25) or (now.month == 1 and now.day <= 31)


def season_key(now: Optional[datetime] = None) -> str:
    """Stable id for the season, e.g. ``ny-2026`` covers Dec 2026 and Jan 2027."""
    now = now or datetime.now()
    year = now.year - 1 if now.month == 1 else now.year
    return f"ny-{year}"


def should_show_greeting(
    now: Optional[datetime] = None, last_seen_season: Optional[str] = None
) -> bool:
    if not is_new_year_season(now):
        return False
    return season_key(now) != last_seen_season
