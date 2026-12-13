# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for stub years: a `week_pattern` subdivision with `stub` inside a `fixed_date` year (fiscalclock 0.3.0, ADR-0024).

Expected results come from fiscal_oracle.py. The anchors in these definitions are illustrative, and each vector's
description says so; the cited Vishay vector is in spec_cited_vectors.py.
"""

from __future__ import annotations

from fiscal_oracle import Calendar
from history_vectors import checked_calendar, entry, with_history
from oracle_vectors import label_cases, locate_cases, nrf_definition, oracle_source, structure_cases, year_cases
from vectorlib import case, coords, fixed_date, naming, scheme, validate_case, vector

CHECKED = "fiscal_oracle.py: Rule.stub_starts and the seven-day bound in Rule.stub_errors; the cross-block checks and naming_errors pass"
TEMPLATES = {"year": "FY{yyyy}", "quarter": "FY{yyyy} Q{q}", "period": "FY{yyyy} P{pp}", "week": "FY{yyyy} W{ww}"}
SHAPE = (
    "Period 1 runs from the fiscal year's first day to the anchor date, periods 2 to n - 1 are whole weeks, and the last period "
    "ends with the fiscal year, so 'weeks' is null for every period and has_extra_week is false. Weeks count from the fiscal year's "
    "first day and nest in periods, so the parent of a week is its period and the weeks of a quarter or period are listed."
)


def stub_subdivision(periods, quarters, month, day, rule) -> dict:
    return {
        "type": "week_pattern",
        "periods": list(periods),
        "quarters": list(quarters),
        "stub": {"anchor": {"month": month, "day": day, "rule": rule}, "absorb": "first_and_last"},
    }


def stub_definition(start_month: int, starts_on: str, sub: dict, year_number: str = "start") -> dict:
    defn = fixed_date(start_month, 1, starts_on, naming({"fy": scheme(year_number, TEMPLATES)}))
    defn["subdivision"] = sub
    return defn


def operation_cases(cal: Calendar, years, dates) -> list[dict]:
    """Structure, locate, navigation and label cases around the given fiscal years."""
    first = years[0]
    k = cal.key_for_scheme_number(first, cal.default_scheme)
    n_periods, n_weeks = cal.count(k, "period"), cal.count(k, "week")
    cases = year_cases(cal, years) + structure_cases(cal, years, levels=("quarter", "period"))
    cases += locate_cases(cal, dates)
    nav = [
        ("parent", {"period": coords("week", first, 1)}),
        ("parent", {"period": coords("week", first, n_weeks)}),
        ("parent", {"period": coords("period", first, 1)}),
        ("children", {"period": coords("quarter", first, 1), "level": "week"}),
        ("children", {"period": coords("period", first, 1), "level": "week"}),
        ("children", {"period": coords("period", first, n_periods), "level": "week"}),
        ("shift", {"period": coords("period", first, n_periods), "n": 1}),
        ("shift", {"period": coords("period", first, 1), "n": -1}),
        ("shift", {"period": coords("week", first, n_weeks), "n": 1}),
    ]
    cases += [case(cal, op, args) for op, args in nav]
    cases += label_cases(cal, [coords("quarter", first, 1), coords("period", first, n_periods), coords("week", first, n_weeks)])
    a, b = dates[0], dates[-1]
    cases.append(case(cal, "dimension", {"start": a, "end_exclusive": b}))
    return cases


def quarter_stub_vector() -> dict:
    """Four 13-week quarters in a calendar year, with the Saturday nearest 1 April as the anchor."""
    defn = stub_definition(1, "sunday", stub_subdivision([13, 13, 13, 13], [1, 1, 1, 1], 4, 1, "nearest"))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2027, 2028, 2032],
                             ["2027-01-01", "2027-04-02", "2027-04-03", "2027-04-04", "2027-12-25", "2027-12-31", "2028-01-01", "2028-01-08"])
    desc = (
        "ILLUSTRATIVE: a fixed_date year from 1 January, weeks from Sunday, four periods of 13 weeks (one per quarter) with stub anchor "
        "the Saturday nearest 1 April. This is the shape of the Vishay definition in research/filers/vishay.md; the years here are not "
        "ones Vishay reports, so nothing is cited. " + SHAPE
    )
    return vector("stub-quarters-nearest", desc, oracle_source(CHECKED), defn, cases)


def monthly_stub_definition() -> dict:
    return stub_definition(4, "monday", stub_subdivision([4, 4, 5] * 4, [3, 3, 3, 3], 4, 28, "nearest"), "end")


def monthly_stub_vector() -> dict:
    """Twelve 4-4-5 periods in a year from 1 April, period 1 ending on the Sunday nearest 28 April."""
    defn = monthly_stub_definition()
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2027, 2029],
                             ["2026-04-01", "2026-04-26", "2026-04-27", "2027-03-28", "2027-03-31", "2027-04-01", "2027-04-05"])
    desc = (
        "ILLUSTRATIVE: a fixed_date year from 1 April numbered by its end, weeks from Monday, twelve periods in a 4-4-5 pattern with stub "
        "anchor the Sunday nearest 28 April, so period 1 has 25 to 31 days and period 12 absorbs the rest of the year. " + SHAPE
    )
    return vector("stub-monthly-nearest", desc, oracle_source(CHECKED), defn, cases)


def history_stub_vector() -> dict:
    """A calendar_months regime, then a stub regime from 1 April 2025."""
    defn = fixed_date(4, 1, "monday", naming({"fy": scheme("end", TEMPLATES)}))
    stub = monthly_stub_definition()
    defn = with_history(defn, entry("2025-04-01", stub["year"], stub["subdivision"]))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2025, 2026], ["2025-03-31", "2025-04-01", "2025-04-27", "2025-04-28", "2026-03-31"])
    desc = (
        "ILLUSTRATIVE: fiscal months from 1 April until a history entry from 2025-04-01 switches to the stub rule of stub-monthly-nearest. "
        "FY2025 ends 2025-03-31 with calendar months, and FY2026 is the first stub year. Invented dates. " + SHAPE
    )
    return vector("stub-history", desc, oracle_source(CHECKED), defn, cases)


def four_period_week_based_vector() -> dict:
    """ADR-0024 allows a 4-entry pattern in any year type: the NRF anchor with one period per quarter."""
    defn = nrf_definition()
    defn["subdivision"] = {"type": "week_pattern", "periods": [13, 13, 13, 13], "quarters": [1, 1, 1, 1], "extra_week": {"period": 4}}
    defn["naming"] = naming({"fy": scheme("start", TEMPLATES)})
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2023, 2024], ["2024-01-28", "2024-02-03", "2024-02-04"])
    desc = (
        "ILLUSTRATIVE: the NRF year anchor (Saturday nearest the end of January, weeks from Sunday) with four periods of 13 weeks, one per "
        "quarter, which ADR-0024 allows in any year type. In a 53-week year such as 2023 the fourth period gains the extra week."
    )
    return vector("week-pattern-four-periods", desc, oracle_source(CHECKED), defn, cases)


def build() -> list[dict]:
    return [quarter_stub_vector(), monthly_stub_vector(), history_stub_vector(), four_period_week_based_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
