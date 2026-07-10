"""Date-only recurrence engine.

Every date in and out is a native `datetime.date` — inherently date-only,
no time-of-day, no timezone. See README for why TZ/DST handling is out of
scope here.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator, Union


# --- Patterns ---------------------------------------------------------

@dataclass(frozen=True)
class OneOff:
    pass


@dataclass(frozen=True)
class Daily:
    interval_days: int  # every N days, N >= 1


@dataclass(frozen=True)
class Weekly:
    weekdays: list[int]  # 0=Mon ... 6=Sun (matches date.weekday())
    interval_weeks: int  # N >= 1


@dataclass(frozen=True)
class Monthly:
    day_of_month: int  # 1-31


Pattern = Union[OneOff, Daily, Weekly, Monthly]


# --- End conditions -----------------------------------------------------

@dataclass(frozen=True)
class Never:
    pass


@dataclass(frozen=True)
class EndDate:
    date: date  # inclusive


@dataclass(frozen=True)
class AfterCount:
    count: int  # K >= 1


EndCondition = Union[Never, EndDate, AfterCount]


@dataclass(frozen=True)
class Rule:
    start_date: date
    pattern: Pattern
    end: EndCondition


# --- Validation ---------------------------------------------------------

def _validate_rule(rule: Rule) -> None:
    p = rule.pattern
    if isinstance(p, Monthly):
        if not (1 <= p.day_of_month <= 31):
            raise ValueError(f"Invalid day_of_month {p.day_of_month!r}: must be an integer 1-31.")
    elif isinstance(p, Daily):
        if p.interval_days < 1:
            raise ValueError(f"Invalid interval_days {p.interval_days!r}: must be a positive integer.")
    elif isinstance(p, Weekly):
        if p.interval_weeks < 1:
            raise ValueError(f"Invalid interval_weeks {p.interval_weeks!r}: must be a positive integer.")
        if not p.weekdays:
            raise ValueError("Invalid weekly pattern: weekdays must be a non-empty list.")
        for wd in p.weekdays:
            if not (0 <= wd <= 6):
                raise ValueError(f"Invalid weekday {wd!r}: must be an integer 0-6.")
    elif isinstance(p, OneOff):
        pass
    else:
        raise TypeError(f"Unknown pattern type: {type(p).__name__}")

    e = rule.end
    if isinstance(e, AfterCount):
        if e.count < 1:
            raise ValueError(f"Invalid after_count {e.count!r}: must be a positive integer.")
    elif isinstance(e, (Never, EndDate)):
        pass
    else:
        raise TypeError(f"Unknown end condition type: {type(e).__name__}")


# --- Monthly generation ---------------------------------------------------

def _days_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _monthly_candidate(year0: int, month0: int, day_of_month: int, k: int) -> date:
    """
    Date for the monthly rule's target day, `k` calendar-months after
    (year0, month0). Anchor day is fixed each month independently and
    clamps to that month's last day when the anchor doesn't exist (e.g. 31
    in February) — it does not drift from a prior clamped value.
    """
    total_month0 = (month0 - 1) + k
    year = year0 + total_month0 // 12
    month = total_month0 % 12 + 1
    day = min(day_of_month, _days_in_month(year, month))
    return date(year, month, day)


def _monthly_candidates(rule: Rule) -> Iterator[date]:
    pattern = rule.pattern
    assert isinstance(pattern, Monthly)
    day_of_month = pattern.day_of_month
    year0, month0 = rule.start_date.year, rule.start_date.month

    # Anchor's first candidate is the current month's clamped day. If that
    # falls before start_date (start_date is only an anchor, not a forced
    # occurrence), the first real occurrence is next month's, which is
    # always >= start_date since it falls in a later calendar month.
    cand0 = _monthly_candidate(year0, month0, day_of_month, 0)
    k = 0 if cand0 >= rule.start_date else 1
    while True:
        yield _monthly_candidate(year0, month0, day_of_month, k)
        k += 1


# --- Weekly generation ---------------------------------------------------

def _weekly_candidates(rule: Rule) -> Iterator[date]:
    """
    Yields dates ascending. Week 0 is the calendar week (Mon-Sun) containing
    start_date; every `interval_weeks`-th week after that is included. Within
    an included week, one candidate per listed weekday, ascending.
    start_date is an anchor only — candidates before it (early weekdays in
    week 0) are excluded, but week 0 still anchors the interval count.
    """
    pattern = rule.pattern
    assert isinstance(pattern, Weekly)
    weekdays = sorted(pattern.weekdays)
    interval = pattern.interval_weeks
    start = rule.start_date
    week0_monday = start - timedelta(days=start.weekday())

    w = 0
    while True:
        if w % interval == 0:
            week_monday = week0_monday + timedelta(weeks=w)
            for wd in weekdays:
                candidate = week_monday + timedelta(days=wd)
                if candidate >= start:
                    yield candidate
        w += 1


# --- Daily / one-off generation ------------------------------------------

def _daily_candidates(rule: Rule) -> Iterator[date]:
    pattern = rule.pattern
    assert isinstance(pattern, Daily)
    interval = pattern.interval_days
    start = rule.start_date
    k = 0
    while True:
        yield start + timedelta(days=interval * k)
        k += 1


def _one_off_candidates(rule: Rule) -> Iterator[date]:
    yield rule.start_date


# --- Shared driver: end condition + window filtering ---------------------

def _collect(
    candidates: Iterator[date],
    end_date_limit: date | None,
    window_start: date,
    window_end: date,
    max_count: float,
) -> list[date]:
    results: list[date] = []
    count = 0
    for candidate in candidates:
        if count >= max_count:
            break
        if end_date_limit is not None and candidate > end_date_limit:
            break
        if candidate > window_end:  # candidates are ascending — safe to stop
            break
        count += 1  # this candidate is occurrence #count, regardless of window
        if candidate >= window_start:
            results.append(candidate)
    return sorted(set(results))


# --- Public API ---------------------------------------------------------

def get_occurrences(rule: Rule, window_start: date, window_end: date) -> list[date]:
    _validate_rule(rule)

    if window_end < window_start:
        raise ValueError(f"Invalid window: window_end ({window_end}) is before window_start ({window_start}).")

    end = rule.end
    end_date_limit = end.date if isinstance(end, EndDate) else None
    max_count = end.count if isinstance(end, AfterCount) else float("inf")

    if isinstance(rule.pattern, Monthly):
        candidates = _monthly_candidates(rule)
    elif isinstance(rule.pattern, Weekly):
        candidates = _weekly_candidates(rule)
    elif isinstance(rule.pattern, Daily):
        candidates = _daily_candidates(rule)
    elif isinstance(rule.pattern, OneOff):
        candidates = _one_off_candidates(rule)
    else:
        raise NotImplementedError(f"Pattern type {type(rule.pattern).__name__!r} is not yet implemented.")

    return _collect(candidates, end_date_limit, window_start, window_end, max_count)
