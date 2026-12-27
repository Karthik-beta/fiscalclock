# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for `infer` (fiscalclock 0.5.0, ADR-0047).

Expected results come from a brute-force search written from spec/api-v1.md with Python's datetime. It lists the period
ends of every definition in the covered space, for every start day, weekday, month and rule, as plain sets of dates, and
keeps those that contain the given dates. It uses no fiscalclock code. The definitions are illustrative.
"""

from __future__ import annotations

import datetime as dt
import json
from functools import lru_cache

from fiscal_oracle import calendar_id, canonical
from oracle_vectors import nrf_definition, oracle_source
from vectorlib import fixed_date, naming, scheme, validate_case, vector, week_based

DAY = dt.timedelta(days=1)
YEARS = range(1985, 2061)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
THIRTEEN = [4] * 13
PATTERNS = (
    ([4, 4, 5] * 4, [3, 3, 3, 3]),
    ([4, 5, 4] * 4, [3, 3, 3, 3]),
    ([5, 4, 4] * 4, [3, 3, 3, 3]),
    (THIRTEEN, [3, 3, 3, 4]),
    (THIRTEEN, [4, 3, 3, 3]),
    (THIRTEEN, [3, 4, 3, 3]),
    (THIRTEEN, [3, 3, 4, 3]),
)
RANK = {"year": 0, "quarter": 1, "period": 2}


def names(year_number: str) -> dict:
    return naming({"fy": scheme(year_number, {"year": "FY{yyyy}"})})


def month_end(year: int, month: int) -> dt.date:
    return dt.date(year + month // 12, month % 12 + 1, 1) - DAY


@lru_cache(maxsize=None)
def week_year_ends(rule: str, month: int, weekday: int) -> tuple:
    """The last day of each year: walk day by day from the month's end to the weekday."""
    out = []
    for year in YEARS:
        target = month_end(year, month)
        near = [target + n * DAY for n in (range(-6, 1) if rule == "last" else range(-3, 4))]
        out += [d for d in near if d.weekday() == weekday]
    return tuple(out)


def levels(quarters: list[int]) -> list[str]:
    out = []
    for q, n in enumerate(quarters):
        out += ["period"] * (n - 1) + ["year" if q == 3 else "quarter"]
    return out


def week_ends(year_ends: tuple, periods: list[int], quarters: list[int], extra: int) -> list[tuple]:
    out = []
    for before, end in zip(year_ends, year_ends[1:]):
        at = before
        for k, (weeks, level) in enumerate(zip(periods, levels(quarters)), 1):
            at += dt.timedelta(weeks=weeks + (k == extra and (end - before).days == 371))
            out.append((at, level))
        assert at == end, (before, end)
    return out


def month_ends(month: int, day: int) -> list[tuple]:
    marks = levels([3, 3, 3, 3])
    out = []
    for year in YEARS:
        for k, level in enumerate(marks, 1):
            m = month - 1 + k
            out.append((dt.date(year + m // 12, m % 12 + 1, day) - DAY, level))
    return out


def candidates(year_ends: list[str], quarter_ends: list[str]):
    """Every (definition, ends, undetermined) in the covered space, in the spec's order."""
    fixed = {}
    for month in range(1, 13):
        for day in range(1, 29):
            missing = ["naming", "week.starts_on"] if quarter_ends else ["naming", "subdivision", "week.starts_on"]
            fixed.setdefault(day == 1, []).append((fixed_date(month, day, "monday", names("end")), month_ends(month, day), missing))
    yield from fixed[True]
    known = dt.date.fromisoformat(year_ends[0])
    for rule in ("last", "nearest"):
        for month in range(1, 13):
            for weekday in range(7):
                ends = week_year_ends(rule, month, weekday)
                if known not in ends:
                    continue
                for periods, quarters in PATTERNS if quarter_ends else PATTERNS[:1]:
                    for quarter in (4, 1, 2, 3) if quarter_ends else (4,):
                        extra = sum(quarters[:quarter])
                        defn = week_based("end", month, "last", rule, WEEKDAYS[(weekday + 1) % 7], periods, quarters, extra,
                                          names("majority" if month == 12 else "end"))
                        missing = ["naming", "subdivision.extra_week.period" if quarter_ends else "subdivision"]
                        yield defn, week_ends(ends, periods, quarters, extra), missing
    yield from fixed[False]


def diverges(first: list[tuple], other: list[tuple], since: dt.date, levels_compared: tuple):
    """The earliest (date, highest level) that is in only one of the two sets."""
    a, b = ({(d, level) for d, level in ends if d >= since and level in levels_compared} for ends in (first, other))
    date = min(a ^ b)[0]
    level, here = min([(RANK[lv], False) for d, lv in a - b if d == date] + [(RANK[lv], True) for d, lv in b - a if d == date])
    return {"date": date.isoformat(), "level": next(k for k, v in RANK.items() if v == level), "this_candidate": here}


def expected(year_ends: list[str], quarter_ends: list[str]) -> dict:
    years = {dt.date.fromisoformat(d) for d in year_ends}
    quarters = {dt.date.fromisoformat(d) for d in quarter_ends}
    found = []
    for defn, ends, missing in candidates(year_ends, quarter_ends):
        if years <= {d for d, level in ends if level == "year"} and quarters <= {d for d, level in ends if level != "period"}:
            found.append((defn, ends, missing))
    compared = ("year", "quarter", "period") if quarter_ends else ("year",)
    since = min(years | quarters)
    return {"candidates": [
        {
            "definition": json.loads(canonical(defn)),
            "undetermined": missing,
            "diverges": None if i == 0 else diverges(found[0][1], ends, since, compared),
        }
        for i, (defn, ends, missing) in enumerate(found)
    ]}


def infer_case(year_ends: list[str], quarter_ends: list[str] | None = None) -> dict:
    args = {"year_ends": year_ends}
    if quarter_ends is not None:
        args["quarter_ends"] = quarter_ends
    return {"op": "infer", "args": args, "expect": expected(year_ends, quarter_ends or [])}


def error_case(args: dict, code: str, path: str) -> dict:
    return {"op": "infer", "args": args, "expect_error": {"code": code, "path": path}}


def describe_case(defn: dict) -> dict:
    return {"op": "describe", "args": {}, "expect_subset": {"calendar_id": calendar_id(defn)}}


def build() -> list[dict]:
    checked = "infer_vectors.py: brute-force search of the covered space with Python's datetime"
    nrf = nrf_definition()
    april = fixed_date(4, 1, "monday", names("end"))
    december = week_based("end", 12, "last", "nearest", "sunday", THIRTEEN, [3, 3, 3, 4], 13, names("majority"))
    return [
        vector(
            "infer-week-based",
            "infer from the year and quarter ends of the NRF 4-5-4 calendar, whose fiscal 2023 has 53 weeks: one year end, three year "
            "ends, and quarter ends without and with the 53-week year's; describe returns the calendar_id (its wording is not part of the API).",
            oracle_source(checked), nrf,
            [
                validate_case(nrf),
                describe_case(nrf),
                infer_case(["2023-01-28"]),
                infer_case(["2022-01-29", "2023-01-28", "2024-02-03"]),
                infer_case(["2023-01-28"], []),
                infer_case(["2023-01-28", "2024-02-03"], ["2022-04-30", "2022-07-30", "2022-10-29"]),
                infer_case(["2024-02-03", "2023-01-28"], ["2023-10-28", "2023-04-29", "2023-07-29"]),
            ],
        ),
        vector(
            "infer-fixed-date",
            "infer for fiscal years from April to March: one year end, which a week-based rule can also give, several, and quarter ends; "
            "years that start on the 6th of a month; dates that no covered definition gives; and argument errors.",
            oracle_source(checked), april,
            [
                validate_case(april),
                describe_case(april),
                infer_case(["2024-03-31"]),
                infer_case(["2024-03-31", "2025-03-31", "2026-03-31"]),
                infer_case(["2024-03-31"], ["2024-06-30", "2024-09-30", "2024-12-31"]),
                infer_case(["2024-04-05"]),
                infer_case(["2024-03-31", "2024-12-31"]),
                infer_case(["2024-03-31"], ["2024-05-31"]),
                error_case({}, "INVALID_ARGUMENT", "year_ends"),
                error_case({"year_ends": []}, "INVALID_ARGUMENT", "year_ends"),
                error_case({"quarter_ends": ["2024-03-31"]}, "INVALID_ARGUMENT", "year_ends"),
                error_case({"year_ends": "2024-03-31"}, "INVALID_ARGUMENT", "year_ends"),
                error_case({"year_ends": ["2024-03-31", 2025]}, "INVALID_ARGUMENT", "year_ends[1]"),
                error_case({"year_ends": ["2024-03-31"], "quarter_ends": ["2024-06-31"]}, "INVALID_DATE", "quarter_ends[0]"),
                error_case({"year_ends": ["2024-03-31"] * 401}, "INVALID_ARGUMENT", "year_ends"),
            ],
        ),
        vector(
            "infer-december",
            "infer for years that end on the Saturday nearest 31 December, in thirteen four-week periods. The year end can fall in either "
            "calendar year, so the placeholder scheme numbers by majority.",
            oracle_source(checked), december,
            [
                validate_case(december),
                infer_case(["2022-12-31"]),
                infer_case(["2019-12-28", "2021-01-02"], ["2020-03-21", "2020-06-13", "2020-09-05"]),
            ],
        ),
    ]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
