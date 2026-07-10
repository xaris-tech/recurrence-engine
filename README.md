# Recurrence Engine

Expands a recurrence rule into concrete task occurrences.

## Running the tests

The test suite is the actual deliverable here — 42 cases proving month-end
handling, exact end conditions, start-date mismatches, and validation, across
all 4 patterns. Everything else is supporting code.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -v      # 42 passed
.venv/bin/ruff check .   # lint, clean
```

CI (`.github/workflows/test.yml`) runs both on every push — see the Actions
tab for a from-scratch, no-trust-me run.

Optional visual test harness (not part of the deliverable, just for
poking at rules by eye):
```bash
.venv/bin/python app.py   # http://127.0.0.1:5000
```

```python
from datetime import date
from recurrence import Rule, Monthly, EndDate, get_occurrences

rule = Rule(date(2024, 1, 31), Monthly(31), EndDate(date(2024, 12, 31)))
get_occurrences(rule, date(2024, 1, 1), date(2024, 3, 31))
# [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31)]
```

## Approach

`Rule` is a `start_date` + a `Pattern` (`OneOff` / `Daily` / `Weekly` / `Monthly`) + an
`EndCondition` (`Never` / `EndDate` / `AfterCount`). Dates are all native
`datetime.date` — no time-of-day, no timezone (see "Timezones / DST" below).

Internally, each pattern is a generator yielding candidate dates in ascending
order forever (`_monthly_candidates`, `_weekly_candidates`, etc). A single
shared driver, `_collect`, consumes that generator and applies end-condition
cutoff, window filtering, and dedup/sort — identically regardless of pattern.
This was deliberate: the pattern-specific logic (the genuinely tricky part —
month-end clamping, week anchoring) is isolated from the cutoff/window logic
(shared, simple, and only needs to be gotten right once). Bullet 2 (weekly)
proved this split works by reusing Bullet 1's driver unchanged.

## Edge cases handled

**Month-end clamping.** "Monthly on the 31st" in February clamps to the last
valid day of that month (Feb 28, or 29 in a leap year). The anchor day (31)
is fixed and independent per month — March goes back to the 31st, it doesn't
drift forward from the clamped 28/29. Rationale: a user who sets "monthly on
the 31st" means the 31st, every month that has one; treating a clamp as
sticky would silently mutate their rule after the first short month.

**start_date that doesn't match the pattern.** `start_date` is an anchor, not
a forced occurrence. For monthly, if the target day-of-month already passed
in `start_date`'s month, the first real occurrence is next month's. For
weekly, if `start_date` falls on a weekday not in the rule's weekday list,
that day is skipped — but the calendar week it's in still counts as "week 0"
for `interval_weeks` purposes. In both cases, every emitted occurrence
satisfies its own rule; nothing is emitted just because it happened to be
where the user typed the start date.

Daily and one-off don't have a "mismatch" case, and that's not an oversight —
it's structural. Daily's pattern *is* "every N days starting from
start_date," so start_date always matches by definition (`_daily_candidates`
starts its sequence there). One-off's pattern *is* start_date — there's
nothing separate for it to mismatch against. Mismatch is only possible for
patterns whose rule (day-of-month, weekday set) is independent of
start_date, which is exactly monthly and weekly.

**End conditions, exactly.**
- `AfterCount(k)` counts occurrences from the rule's true start, independent
  of whatever window you query through. Querying a narrow window that only
  partially overlaps the full k-occurrence sequence does not change what
  "occurrence #k" is — it only changes what's returned.
- `EndDate(d)` is inclusive: an occurrence landing exactly on `d` is
  included; the next one is not.
- `Never` is bounded only by the query window.

**Window bounds.** Both `window_start` and `window_end` are inclusive.

**Invalid rules fail loudly.** Bad interval (`<= 1`), empty weekday list,
out-of-range weekday or day-of-month, non-positive `after_count`, or an
inverted window all raise `ValueError` with a specific message. This system
feeds real scheduling decisions — a silently-empty result for a malformed
rule is worse than a crash, because it looks like "no tasks today" instead
of "something is wrong."

## Where it would break

- **No "Nth weekday of month" patterns** (e.g. "2nd Tuesday"). Only
  fixed-day-of-month monthly recurrence is supported. See extension path
  below.
- **No timezone or DST awareness.** All dates are timezone-naive calendar
  days. See below.
- **No rule composition** — no exclusion dates, no holiday skip lists, no
  combining two rules. Each `Rule` is independent.
- **Very large windows with `Never` + a small interval** are still O(number
  of occurrences in the window) — fine for any realistic scheduling horizon,
  but not designed for, say, expanding a daily rule across a 50-year window.

## Extending to "2nd Tuesday of each month"

Add a new pattern, e.g. `NthWeekdayOfMonth(weekday: int, ordinal: int)`
(`ordinal` positive for "2nd", or `-1` for "last"). Generation: for each
candidate month, list all dates matching `weekday` in that month (there are
always 4 or 5), then pick the `ordinal`-th (or the last, for `ordinal=-1`).

This needs the same clamp-vs-skip decision Bullet 1 made for day-of-month:
"5th Tuesday of the month" doesn't exist in most months. I'd resolve it the
same way for consistency — either clamp to the last matching weekday in that
month, or skip the month entirely — and document the choice next to the
pattern, exactly like `Monthly`'s clamp behavior is documented here. The rest
of the architecture (a generator yielding ascending candidates, consumed by
the existing `_collect` driver) doesn't change at all — this is precisely
what the generator/driver split was for.

## Timezones / DST

Out of scope for this module by design (see PRD) — everything here is a
timezone-naive calendar date. To extend it:

1. Add an IANA zone name (e.g. `"America/New_York"`) and a local
   time-of-day to `Rule`, since "an occurrence" becomes a specific instant,
   not just a calendar day.
2. Keep pattern generation exactly as-is — it operates on calendar dates,
   which are correct in any timezone. Only convert to a concrete instant
   (using `zoneinfo`) as a final step, per occurrence.
3. Handle the two DST edge cases explicitly at that conversion step:
   - **Spring-forward gap**: the local time doesn't exist that day (e.g.
     2:30 AM on the day clocks jump from 2 to 3). Policy: shift forward to
     the next valid instant.
   - **Fall-back ambiguity**: the local time occurs twice. Policy: prefer
     the first occurrence (standard offset, via `fold=0`), documented
     explicitly like every other ambiguous-behavior decision in this
     module.
   Both policies need to be picked and written down the same way
   month-end clamping was — silently picking one without documenting it is
   exactly the kind of hidden inconsistency this module was built to avoid.
