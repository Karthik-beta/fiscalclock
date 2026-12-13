# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for special periods: `subdivision.special_periods` (fiscalclock 0.3.0, ADR-0034).

Expected results come from fiscal_oracle.py. The definitions are illustrative, and each vector's description says so.
"""

from __future__ import annotations

from fiscal_oracle import Calendar
from history_vectors import checked_calendar, entry, with_history
from oracle_vectors import label_cases, locate_cases, nrf_definition, oracle_source
from vectorlib import case, coords, fixed_date, naming, scheme, validate_case, vector

CHECKED = "fiscal_oracle.py: the special periods appended in Calendar._make_spans, and Calendar.shift, parent, children and parse"
TEMPLATES = {"year": "FY{yyyy}", "quarter": "FY{yyyy} Q{q}", "period": "FY{yyyy} P{pp}", "week": "FY{yyyy} W{ww}"}
SHAPE = (
    "Special period j is period n + j, where n is the number of regular periods; its start and end_exclusive are both the fiscal "
    "year's end_exclusive, so days is 0 and last_day is the day before start. It belongs to the last quarter, locate never returns it, "
    "shifting it is INVALID_ARGUMENT at period, shifting a regular period skips it, and the dimension has no row for it."
)


def operation_cases(cal: Calendar, year: int, dates) -> list[dict]:
    k = cal.key_for_scheme_number(year, cal.default_scheme)
    n, s = cal.count(k, "period"), cal.special(k)
    last_q = cal.count(k, "quarter")
    cases = [case(cal, "period", {"level": "period", "year": year, "index": i}) for i in range(n - 1, n + s + 2)]
    cases += locate_cases(cal, dates)
    nav = [
        ("children", {"period": coords("year", year), "level": "period"}),
        ("children", {"period": coords("quarter", year, last_q), "level": "period"}),
        ("children", {"period": coords("quarter", year, 1), "level": "period"}),
        ("children", {"period": coords("period", year, n + 1), "level": "week"}),
        ("parent", {"period": coords("period", year, n + s)}),
        ("shift", {"period": coords("period", year, n), "n": 1}),
        ("shift", {"period": coords("period", year, 1), "n": -1}),
        ("shift", {"period": coords("period", year, n + 1), "n": 1}),
        ("shift", {"period": coords("period", year, n + 1), "n": 0}),
    ]
    cases += [case(cal, op, args) for op, args in nav]
    cases += label_cases(cal, [coords("period", year, n), coords("period", year, n + 1), coords("period", year, n + s)])
    cases.append(case(cal, "dimension", {"start": dates[0], "end_exclusive": dates[-1]}))
    return cases


def sap_definition() -> dict:
    defn = fixed_date(4, 1, "monday", naming({"fy": scheme("start", TEMPLATES)}))
    defn["subdivision"]["special_periods"] = 4
    return defn


def sap_vector() -> dict:
    defn = sap_definition()
    cal = checked_calendar(defn)
    cases = [validate_case(defn)] + operation_cases(cal, 2024, ["2025-03-30", "2025-03-31", "2025-04-01", "2025-04-02"])
    desc = (
        "ILLUSTRATIVE: fiscal months from 1 April with four special periods, the shape of an SAP fiscal year variant with 12 posting "
        "periods and 4 special periods; not checked against any company's configuration. " + SHAPE
    )
    return vector("special-periods-calendar-months", desc, oracle_source(CHECKED), defn, cases)


def week_vector() -> dict:
    defn = nrf_definition()
    defn["subdivision"]["special_periods"] = 1
    defn["naming"] = naming({"fy": scheme("start", TEMPLATES)})
    cal = checked_calendar(defn)
    cases = [validate_case(defn)] + operation_cases(cal, 2023, ["2024-01-28", "2024-02-03", "2024-02-04", "2024-02-05"])
    desc = (
        "ILLUSTRATIVE: the NRF 4-5-4 year (Saturday nearest the end of January, weeks from Sunday) with one special period, period 13. "
        "In a week_pattern year its weeks is 0 and its children at the week level are empty; 2023 is a 53-week year. " + SHAPE
    )
    return vector("special-periods-week-pattern", desc, oracle_source(CHECKED), defn, cases)


def history_vector() -> dict:
    defn = fixed_date(4, 1, "monday", naming({"fy": scheme("end", TEMPLATES)}))
    later = sap_definition()
    later["subdivision"]["special_periods"] = 2
    defn = with_history(defn, entry("2025-04-01", later["year"], later["subdivision"]))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)] + operation_cases(cal, 2026, ["2026-03-31", "2026-04-01", "2026-04-02"])
    cases.append(case(cal, "period", {"level": "period", "year": 2025, "index": 13}))
    desc = (
        "ILLUSTRATIVE: fiscal months from 1 April without special periods until a history entry from 2025-04-01 adds two. FY2025 has "
        "no period 13; FY2026 has periods 13 and 14. Invented history. " + SHAPE
    )
    return vector("special-periods-history", desc, oracle_source(CHECKED), defn, cases)


def build() -> list[dict]:
    return [sap_vector(), week_vector(), history_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
