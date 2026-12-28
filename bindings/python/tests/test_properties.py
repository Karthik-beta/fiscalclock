# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Hypothesis properties of the typed API over generated definitions (ADR-0040).

No expected value is written down: each property relates two calls, such as
parse and format, or the typed API and the core's JSON.
"""

import dataclasses
import datetime as dt
import json
import unittest

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from fiscalclock import FiscalCalendar, call_json, validate

# derandomize: every run tries the same examples, so CI cannot fail by chance.
# Keep a failing case as an @example on its test.
CI = settings(
    derandomize=True, database=None, deadline=None, max_examples=50, suppress_health_check=[HealthCheck.too_slow]
)

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
PATTERNS = [
    ([4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], [3, 3, 3, 3]),
    ([4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5], [3, 3, 3, 3]),
    ([5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4], [3, 3, 3, 3]),
    ([4] * 13, [3, 3, 3, 4]),
]
YEAR_NUMBERS = ["start", "end", "majority"]
TEMPLATES = {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}", "period": "P{pp} FY{yyyy}", "week": "W{ww} FY{yyyy}"}


def _definition(year, week_start, subdivision, year_number):
    return {
        "spec_version": 1,
        "year": year,
        "week": {"starts_on": week_start, "numbering": "contains_start"},
        "subdivision": subdivision,
        "naming": {"default": "fy", "schemes": {"fy": {"year_number": year_number, "templates": TEMPLATES}}},
    }


@st.composite
def definitions(draw):
    weekday = draw(st.sampled_from(WEEKDAYS))
    year_number = draw(st.sampled_from(YEAR_NUMBERS))
    month = draw(st.integers(1, 12))
    if draw(st.booleans()):
        periods, quarters = draw(st.sampled_from(PATTERNS))
        anchor = {
            "edge": draw(st.sampled_from(["start", "end"])),
            "month": month,
            "day": draw(st.one_of(st.just("last"), st.integers(1, 28))),
            "rule": draw(st.sampled_from(["last", "first", "nearest"])),
        }
        subdivision = {
            "type": "week_pattern",
            "periods": periods,
            "quarters": quarters,
            "extra_week": {"period": draw(st.integers(1, len(periods)))},
        }
        return _definition({"type": "week_based", "anchor": anchor}, weekday, subdivision, year_number)
    day = draw(st.integers(1, 31))
    year = {"type": "fixed_date", "start": {"month": month, "day": day}}
    if day >= 29:
        year["short_month"] = draw(st.sampled_from(["clamp", "next"]))
    quarters = draw(st.sampled_from([[3, 3, 3, 3], [1, 2, 3, 6], [12]]))
    subdivision = {"type": "calendar_months", "month_start_day": day, "quarters": quarters}
    return _definition(year, weekday, subdivision, year_number)


DATES = st.dates(dt.date(1900, 1, 1), dt.date(2200, 12, 31))


def _calendar(definition):
    # Validation refuses some combinations, for example a year numbering that
    # would skip a number.
    assume("ok" in validate(definition))
    return FiscalCalendar(definition)


def _levels(location):
    return [location.year, location.quarter, location.period, location.week]


def _plain(value):
    """A typed result as the JSON value it came from."""
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if dataclasses.is_dataclass(value):
        value = dataclasses.asdict(value)
    return json.loads(json.dumps(value, default=dt.date.isoformat))


class Properties(unittest.TestCase):
    @CI
    @given(definitions(), DATES)
    def test_parse_inverts_format(self, definition, date):
        cal = _calendar(definition)
        for period in _levels(cal.locate(date)):
            self.assertEqual(cal.parse(cal.format(period)), period)

    @CI
    @given(definitions(), DATES, st.integers(-120, 120))
    def test_shift_round_trips(self, definition, date, n):
        cal = _calendar(definition)
        for period in _levels(cal.locate(date)):
            moved = cal.shift(period, n)
            self.assertEqual(moved.level, period.level)
            self.assertEqual(cal.shift(moved, -n), period)
            self.assertEqual(cal.shift(period, 1).start, period.end_exclusive)

    @CI
    @given(definitions(), DATES, st.sampled_from(["quarter", "period", "week"]))
    def test_typed_results_equal_the_json(self, definition, date, level):
        cal = _calendar(definition)
        text = json.dumps(definition)
        location = cal.locate(date)
        year = location.year
        period = getattr(location, level)
        ref = {"level": level, "year": period.year, "index": period.index}
        day = date.isoformat()
        end = date + dt.timedelta(days=40)
        span = {"start": day, "end_exclusive": end.isoformat()}
        rows = [
            {"label": cal.format(period), "start": period.start.isoformat(), "end": period.last_day.isoformat()},
            {**ref, "start": day, "end": day},
        ]
        cases = [
            ("locate", {"date": day}, location),
            ("period", ref, cal.period(level, period.year, period.index)),
            ("shift", {"period": ref, "n": 3}, cal.shift(period, 3)),
            ("parent", {"period": ref}, cal.parent(period)),
            ("children", {"period": {"level": "year", "year": year.year}, "level": level}, cal.children(year, level)),
            ("years", {"from": year.year, "to": year.year + 2}, cal.years(year.year, year.year + 2)),
            ("format", {"period": ref}, {"label": cal.format(period), "scheme": "fy"}),
            ("parse", {"label": cal.format(period)}, cal.parse(cal.format(period))),
            ("dimension", span, cal.dimension(date, end)),
            ("dimension_csv", span, cal.dimension_csv(day, end)),
            ("overlapping", {"level": level, **span}, cal.overlapping(level, date, end)),
            ("to_date", {"level": level, "date": day}, cal.to_date(level, date)),
            ("trailing", {"level": level, "date": day, "n": 5}, cal.trailing(level, day, 5)),
            ("check", {"ends": "inclusive", "rows": rows}, cal.check(rows, "inclusive")),
            ("explain", {"date": day}, cal.explain(date)),
        ]
        for op, args, typed in cases:
            raw = cal.call_json(op, json.dumps(args))
            self.assertEqual(raw, call_json(text, op, json.dumps(args)), op)
            self.assertEqual(_plain(typed), json.loads(raw), op)


if __name__ == "__main__":
    unittest.main()
