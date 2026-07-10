from datetime import date

import pytest

from recurrence import AfterCount, Daily, EndDate, Monthly, Never, OneOff, Rule, Weekly, get_occurrences


def test_monthly_fires_on_given_day_in_ordinary_months():
    rule = Rule(date(2024, 1, 15), Monthly(15), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 4, 30)) == [
        date(2024, 1, 15),
        date(2024, 2, 15),
        date(2024, 3, 15),
        date(2024, 4, 15),
    ]


def test_monthly_clamps_leap_year_feb_and_anchor_does_not_drift():
    rule = Rule(date(2024, 1, 31), Monthly(31), Never())
    # 2024 is a leap year: Feb clamps to 29, not 28.
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 5, 31)) == [
        date(2024, 1, 31),
        date(2024, 2, 29),  # clamped (leap year)
        date(2024, 3, 31),  # anchor un-clamps — NOT 2024-03-29
        date(2024, 4, 30),  # clamped (30-day month)
        date(2024, 5, 31),
    ]


def test_monthly_clamps_feb_to_28_in_non_leap_year():
    rule = Rule(date(2023, 1, 31), Monthly(31), Never())
    assert get_occurrences(rule, date(2023, 1, 1), date(2023, 3, 31)) == [
        date(2023, 1, 31),
        date(2023, 2, 28),
        date(2023, 3, 31),
    ]


def test_start_date_is_anchor_only_not_forced_occurrence():
    # start_date (Jan 20) is after this month's target day (15) — Jan 15 must
    # NOT appear; the rule's own day-of-month is never violated.
    rule = Rule(date(2024, 1, 20), Monthly(15), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 3, 31)) == [
        date(2024, 2, 15),
        date(2024, 3, 15),
    ]


def test_after_count_is_exact_and_independent_of_query_window():
    rule = Rule(date(2024, 1, 15), Monthly(15), AfterCount(5))
    # Full sequence: Jan15..May15 — Jun15 must NOT appear even though the
    # window extends well past occurrence #5.
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 15),
        date(2024, 2, 15),
        date(2024, 3, 15),
        date(2024, 4, 15),
        date(2024, 5, 15),
    ]
    # Narrow window mid-sequence must not change what "#5" means.
    assert get_occurrences(rule, date(2024, 4, 1), date(2024, 12, 31)) == [
        date(2024, 4, 15),
        date(2024, 5, 15),
    ]


def test_end_date_cutoff_is_exact_and_inclusive():
    rule = Rule(date(2024, 1, 15), Monthly(31), EndDate(date(2024, 3, 31)))
    # Occurrence lands exactly on end_date (Mar 31) — must be included.
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 31),
        date(2024, 2, 29),
        date(2024, 3, 31),
    ]


def test_end_date_excludes_day_immediately_after_it():
    rule = Rule(date(2024, 1, 15), Monthly(15), EndDate(date(2024, 3, 14)))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 15),
        date(2024, 2, 15),
    ]


def test_window_bounds_are_both_inclusive():
    rule = Rule(date(2024, 1, 15), Monthly(15), Never())
    assert get_occurrences(rule, date(2024, 2, 15), date(2024, 3, 15)) == [
        date(2024, 2, 15),
        date(2024, 3, 15),
    ]
    # Narrowing by a single day on either side excludes that occurrence.
    assert get_occurrences(rule, date(2024, 2, 16), date(2024, 3, 14)) == []


def test_returns_ordered_deduplicated_results():
    rule = Rule(date(2024, 1, 15), Monthly(15), Never())
    result = get_occurrences(rule, date(2024, 1, 1), date(2024, 6, 30))
    assert result == sorted(result)
    assert len(set(result)) == len(result)


def test_invalid_day_of_month_raises():
    rule = Rule(date(2024, 1, 15), Monthly(32), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31))


def test_day_of_month_zero_raises():
    rule = Rule(date(2024, 1, 15), Monthly(0), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31))


def test_after_count_zero_raises():
    rule = Rule(date(2024, 1, 15), Monthly(15), AfterCount(0))
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31))


def test_inverted_window_raises():
    rule = Rule(date(2024, 1, 15), Monthly(15), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 6, 1), date(2024, 1, 1))


# --- Weekly ---------------------------------------------------------------

def test_weekly_every_week_multi_weekday_expansion():
    # 2024-01-01 is a Monday.
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], 1), Never())  # Mon/Wed/Fri
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 14)) == [
        date(2024, 1, 1),   # Mon
        date(2024, 1, 3),   # Wed
        date(2024, 1, 5),   # Fri
        date(2024, 1, 8),   # Mon
        date(2024, 1, 10),  # Wed
        date(2024, 1, 12),  # Fri
    ]


def test_weekly_every_n_weeks_anchored_to_calendar_week_of_start_date():
    # 2024-01-01 (Mon) is week 0 (included). Week 1 skipped. Week 2 included.
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], 2), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 21)) == [
        date(2024, 1, 1),   # week 0
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 15),  # week 2 (week 1 skipped entirely)
        date(2024, 1, 17),
        date(2024, 1, 19),
    ]


def test_weekly_start_date_mismatch_still_anchors_week_count():
    # start_date=2024-01-02 is a Tuesday, not in the weekday set. It's an
    # anchor only: week 0 = week of Jan 2 (Mon Jan 1 - Sun Jan 7). Jan 1
    # (Mon) is excluded because it's before start_date, but week 0 still
    # counts as the interval anchor.
    rule = Rule(date(2024, 1, 2), Weekly([0, 2, 4], 1), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 10)) == [
        date(2024, 1, 3),  # Wed — first real occurrence, NOT Jan 1
        date(2024, 1, 5),  # Fri
        date(2024, 1, 8),  # Mon (week 1)
        date(2024, 1, 10),  # Wed (week 1)
    ]


def test_weekly_after_count_exact_and_independent_of_window():
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], 1), AfterCount(4))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
        date(2024, 1, 8),
    ]


def test_weekly_end_date_inclusive_cutoff():
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], 1), EndDate(date(2024, 1, 5)))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
    ]


def test_weekly_invalid_interval_weeks_raises():
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], 0), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


def test_weekly_empty_weekdays_raises():
    rule = Rule(date(2024, 1, 1), Weekly([], 1), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


def test_weekly_out_of_range_weekday_raises():
    rule = Rule(date(2024, 1, 1), Weekly([7], 1), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


# --- Daily ------------------------------------------------------------

def test_daily_every_n_days_spacing():
    rule = Rule(date(2024, 1, 1), Daily(3), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 15)) == [
        date(2024, 1, 1),
        date(2024, 1, 4),
        date(2024, 1, 7),
        date(2024, 1, 10),
        date(2024, 1, 13),
    ]


def test_daily_partial_window_clips_both_edges():
    rule = Rule(date(2024, 1, 1), Daily(3), Never())
    # Window starts after the 1st occurrence and ends before a later one.
    assert get_occurrences(rule, date(2024, 1, 5), date(2024, 1, 11)) == [
        date(2024, 1, 7),
        date(2024, 1, 10),
    ]


def test_daily_every_1_day():
    rule = Rule(date(2024, 1, 1), Daily(1), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 4)) == [
        date(2024, 1, 1),
        date(2024, 1, 2),
        date(2024, 1, 3),
        date(2024, 1, 4),
    ]


def test_daily_after_count_exact():
    rule = Rule(date(2024, 1, 1), Daily(2), AfterCount(3))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
    ]


def test_daily_invalid_interval_days_raises():
    rule = Rule(date(2024, 1, 1), Daily(0), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


def test_daily_negative_interval_days_raises():
    rule = Rule(date(2024, 1, 1), Daily(-1), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


def test_daily_end_date_cutoff_is_exact_and_inclusive():
    rule = Rule(date(2024, 1, 1), Daily(3), EndDate(date(2024, 1, 7)))
    # Sequence would be Jan1, Jan4, Jan7, Jan10... end_date lands exactly on
    # Jan7 (included); Jan10 must NOT appear.
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [
        date(2024, 1, 1),
        date(2024, 1, 4),
        date(2024, 1, 7),
    ]


def test_daily_crosses_year_boundary():
    rule = Rule(date(2023, 12, 28), Daily(2), Never())
    assert get_occurrences(rule, date(2023, 12, 28), date(2024, 1, 5)) == [
        date(2023, 12, 28),
        date(2023, 12, 30),
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 5),
    ]


def test_daily_returns_ordered_deduplicated_results():
    rule = Rule(date(2024, 1, 1), Daily(2), Never())
    result = get_occurrences(rule, date(2024, 1, 1), date(2024, 2, 1))
    assert result == sorted(result)
    assert len(set(result)) == len(result)


# --- One-off ------------------------------------------------------------

def test_one_off_inside_window_returns_single_date():
    rule = Rule(date(2024, 3, 10), OneOff(), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [date(2024, 3, 10)]


def test_one_off_outside_window_returns_empty():
    rule = Rule(date(2024, 3, 10), OneOff(), Never())
    assert get_occurrences(rule, date(2024, 4, 1), date(2024, 12, 31)) == []
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 3, 9)) == []


def test_one_off_exactly_on_window_boundary_is_included():
    rule = Rule(date(2024, 3, 10), OneOff(), Never())
    assert get_occurrences(rule, date(2024, 3, 10), date(2024, 3, 10)) == [date(2024, 3, 10)]


def test_one_off_end_date_on_or_after_start_still_includes_it():
    rule = Rule(date(2024, 3, 10), OneOff(), EndDate(date(2024, 3, 10)))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [date(2024, 3, 10)]


def test_one_off_end_date_before_start_excludes_it():
    rule = Rule(date(2024, 3, 10), OneOff(), EndDate(date(2024, 3, 9)))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == []


def test_one_off_after_count_still_returns_single_date():
    rule = Rule(date(2024, 3, 10), OneOff(), AfterCount(5))
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31)) == [date(2024, 3, 10)]


# --- Cross-cutting: negative/edge validation, year boundaries -------------

def test_negative_day_of_month_raises():
    rule = Rule(date(2024, 1, 15), Monthly(-5), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31))


def test_negative_after_count_raises():
    rule = Rule(date(2024, 1, 15), Monthly(15), AfterCount(-1))
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 12, 31))


def test_weekly_negative_interval_weeks_raises():
    rule = Rule(date(2024, 1, 1), Weekly([0, 2, 4], -1), Never())
    with pytest.raises(ValueError):
        get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 31))


def test_weekly_unsorted_weekdays_input_still_yields_ascending_output():
    # Weekdays passed out of order (Fri, Mon, Wed) — output must still be
    # chronological, proving the engine sorts them rather than trusting
    # input order.
    rule = Rule(date(2024, 1, 1), Weekly([4, 0, 2], 1), Never())
    assert get_occurrences(rule, date(2024, 1, 1), date(2024, 1, 7)) == [
        date(2024, 1, 1),  # Mon
        date(2024, 1, 3),  # Wed
        date(2024, 1, 5),  # Fri
    ]


def test_weekly_crosses_year_boundary():
    # 2023-12-25 is a Monday.
    rule = Rule(date(2023, 12, 25), Weekly([0, 4], 1), Never())
    assert get_occurrences(rule, date(2023, 12, 25), date(2024, 1, 8)) == [
        date(2023, 12, 25),  # Mon
        date(2023, 12, 29),  # Fri
        date(2024, 1, 1),    # Mon
        date(2024, 1, 5),    # Fri
        date(2024, 1, 8),    # Mon
    ]


def test_monthly_crosses_year_boundary_with_clamp():
    # Day 31 starting in November: Nov has no 31st (clamps to 30), Dec has
    # a 31st (anchor un-clamps), Jan has a 31st too.
    rule = Rule(date(2023, 11, 30), Monthly(31), Never())
    assert get_occurrences(rule, date(2023, 11, 1), date(2024, 1, 31)) == [
        date(2023, 11, 30),  # clamped (Nov has 30 days)
        date(2023, 12, 31),  # anchor un-clamps
        date(2024, 1, 31),
    ]
