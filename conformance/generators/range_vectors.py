# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for the range operations `overlapping`, `to_date` and `trailing` (fiscalclock 0.4.0, ADR-0043).

Expected results come from fiscal_oracle.py, which selects spans by date and walks back through each fiscal year's spans;
it does not use its own `shift`. The definitions are illustrative, and each vector's description says so.
"""

from __future__ import annotations

from fiscal_oracle import Calendar, iso
from history_vectors import checked_calendar, jul_to_apr_definition
from oracle_vectors import nrf_definition, oracle_source
from special_vectors import sap_definition
from vectorlib import case, validate_case, vector

CHECKED = "fiscal_oracle.py: Calendar.overlapping, to_date and trailing"
LEVELS = ("year", "quarter", "period", "week")


def ov(cal: Calendar, level: str, start: str, end: str) -> dict:
    return case(cal, "overlapping", {"level": level, "start": start, "end_exclusive": end})


def td(cal: Calendar, level: str, date: str) -> dict:
    return case(cal, "to_date", {"level": level, "date": date})


def tr(cal: Calendar, level: str, date: str, n) -> dict:
    return case(cal, "trailing", {"level": level, "date": date, "n": n})


def nrf_vector() -> dict:
    defn = nrf_definition()
    cal = Calendar(defn)
    cases = [validate_case(defn)]
    # NRF fiscal 2023 is the 53-week year 2023-01-29..2024-02-03.
    cases += [ov(cal, level, "2024-01-20", "2024-02-20") for level in LEVELS]
    cases += [
        ov(cal, "year", "2022-06-01", "2025-06-01"),
        ov(cal, "week", "2024-02-03", "2024-02-04"),
        ov(cal, "week", "2024-02-04", "2024-02-04"),
        ov(cal, "quarter", "2023-10-29", "2024-02-04"),
    ]
    cases += [td(cal, level, date) for level in LEVELS for date in ("2024-02-03", "2024-02-04", "2023-07-15")]
    cases += [
        tr(cal, "quarter", "2024-03-15", 5),
        tr(cal, "week", "2024-02-10", 3),
        tr(cal, "period", "2024-02-04", 13),
        tr(cal, "year", "2024-02-04", 1),
    ]
    cases += [
        tr(cal, "week", "2024-02-04", 0),
        tr(cal, "week", "2024-02-04", 10_001),
        tr(cal, "week", "2024-02-04", -1),
        tr(cal, "week", "2024-02-04", "3"),
        tr(cal, "week", "2024-02-04", 1.5),
        tr(cal, "month", "2024-02-04", 3),
        td(cal, "day", "2024-02-04"),
        ov(cal, "week", "2024-02-05", "2024-02-04"),
        ov(cal, "year", "1700-01-01", "2100-01-02"),
        ov(cal, "week", "2024-02-30", "2024-03-04"),
        td(cal, "week", "2024-13-01"),
    ]
    desc = (
        "Range operations on the NRF 4-5-4 calendar around fiscal 2023, the 53-week year 2023-01-29..2024-02-03: "
        "overlapping at every level across its end, an empty range, to_date on its last day, the next year's first day "
        "and a mid-year day, trailing across the year boundary, and argument errors (n of 0, 10,001, -1, a string and "
        "1.5; an unknown level; a reversed range; a range of 146,098 days; invalid dates)."
    )
    return vector("range-operations-nrf", desc, oracle_source(CHECKED), defn, cases)


def special_vector() -> dict:
    defn = sap_definition()
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += [
        ov(cal, "period", "2025-03-15", "2025-04-15"),
        ov(cal, "quarter", "2025-01-01", "2025-04-02"),
        td(cal, "period", "2025-03-31"),
        tr(cal, "period", "2025-04-10", 3),
        tr(cal, "quarter", "2025-04-10", 2),
    ]
    desc = (
        "ILLUSTRATIVE: fiscal months from 1 April with four special periods (periods 13 to 16, zero days at the year's end). "
        "Special periods hold no days, so overlapping never returns them, and trailing skips them as shift does: the "
        "periods before P01 FY2025 are P12 and P11 FY2024."
    )
    return vector("range-operations-special-periods", desc, oracle_source(CHECKED), defn, cases)


def history_vector() -> dict:
    defn = jul_to_apr_definition()
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += [ov(cal, level, "2024-05-01", "2025-06-01") for level in ("year", "quarter", "period")]
    cases += [
        td(cal, "year", "2025-01-15"),
        tr(cal, "year", "2025-05-01", 3),
        tr(cal, "quarter", "2025-05-01", 6),
    ]
    desc = (
        "ILLUSTRATIVE: July to June fiscal years until a nine-month transition year 2024-07-01..2025-03-31 of three "
        "quarters, then April to March. overlapping and trailing cross the transition, which has three quarters."
    )
    return vector("range-operations-history", desc, oracle_source(CHECKED), defn, cases)


def edges_vector() -> dict:
    defn = nrf_definition()
    cal = Calendar(defn)
    first, last = cal.seq[0], cal.seq[-1]
    cases = [validate_case(defn)]
    cases += [
        tr(cal, "year", iso(first.start), 1),
        tr(cal, "year", iso(first.start), 2),
        tr(cal, "week", iso(first.start + 7), 3),
        tr(cal, "year", iso(last.start), 10_000),
        ov(cal, "week", iso(first.start - 1), iso(first.start + 1)),
        ov(cal, "week", iso(last.end - 1), iso(last.end + 1)),
        ov(cal, "year", iso(last.end - 3), iso(last.end)),
        td(cal, "year", iso(first.start - 1)),
        td(cal, "week", iso(last.end - 1)),
    ]
    desc = (
        "Range operations at the edges of the supported range of the NRF calendar: trailing that would need a year "
        "or week before the first supported fiscal year (OUT_OF_RANGE at n, including n = 10,000 years), overlapping "
        "ranges that reach past either end (OUT_OF_RANGE at start or end_exclusive), and to_date before the first and on "
        "the last supported day."
    )
    return vector("range-operations-range-edges", desc, oracle_source(CHECKED + "; ordinal arithmetic beyond the datetime range"), defn, cases)


def build() -> list[dict]:
    return [nrf_vector(), special_vector(), history_vector(), edges_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
