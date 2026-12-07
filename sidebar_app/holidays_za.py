"""South African public holidays, worked out for any year (no internet needed).

Public Holidays Act 36 of 1994: twelve holidays, two of them tied to Easter,
and "whenever any public holiday falls on a Sunday, the Monday following on
it shall be a public holiday". Once-off holidays the President declares
(election days, special occasions such as 27 December 2022) cannot be
predicted and are not included; add them as calendar notes if needed.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

FIXED = (
    (1, 1, "New Year's Day"),
    (3, 21, "Human Rights Day"),
    (4, 27, "Freedom Day"),
    (5, 1, "Workers' Day"),
    (6, 16, "Youth Day"),
    (8, 9, "National Women's Day"),
    (9, 24, "Heritage Day"),
    (12, 16, "Day of Reconciliation"),
    (12, 25, "Christmas Day"),
    (12, 26, "Day of Goodwill"),
)


def easter_sunday(year: int) -> date:
    """Western (Gregorian) Easter Sunday; anonymous Gregorian algorithm."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


@lru_cache(maxsize=64)
def public_holidays(year: int) -> tuple[tuple[date, str], ...]:
    """(date, name) pairs for ``year``, in date order, including Mondays
    that are holidays because a holiday fell on the Sunday."""
    if year < 1995:
        return ()
    easter = easter_sunday(year)
    days = [(date(year, m, d), name) for m, d, name in FIXED]
    days += [(easter - timedelta(days=2), "Good Friday"), (easter + timedelta(days=1), "Family Day")]
    taken = {d for d, _ in days}
    extra = []
    for d, name in days:
        if d.weekday() == 6:                            # Sunday
            monday = d + timedelta(days=1)
            # Christmas on a Sunday: the Monday is already Day of Goodwill.
            if monday not in taken:
                extra.append((monday, f"{name}{MONDAY_SUFFIX}"))
                taken.add(monday)
    return tuple(sorted(days + extra))


MONDAY_SUFFIX = " (Monday holiday)"
FIXED_NAMES = frozenset(name for _m, _d, name in FIXED)


def base_name(name: str) -> str:
    """The holiday a Monday holiday stands in for ("Freedom Day (Monday holiday)" -> "Freedom Day")."""
    return name[:-len(MONDAY_SUFFIX)] if name.endswith(MONDAY_SUFFIX) else name


def same_date_every_year(name: str) -> bool:
    """True for the fixed-date holidays; False for Easter ones and Monday holidays."""
    return name in FIXED_NAMES


def holidays_between(start: date, end: date) -> list[tuple[date, str]]:
    out = []
    for year in range(start.year, end.year + 1):
        out += [(d, n) for d, n in public_holidays(year) if start <= d <= end]
    return out
