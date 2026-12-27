# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for `check`, a dataset's periods against a calendar (ADR-0056, proposed).

Expected results come from fiscal_oracle.py, which compares a row's first day and number of days with the period's.
The definitions are illustrative, and each vector's description says what they cover.
"""

from __future__ import annotations

from fiscal_oracle import Calendar
from history_vectors import checked_calendar, oct_to_apr_definition
from oracle_vectors import nrf_definition, oracle_source
from special_vectors import sap_definition
from vectorlib import case, fixed_date, naming, scheme, validate_case, vector

CHECKED = "fiscal_oracle.py: Calendar.check"


def ck(cal: Calendar, ends, *rows) -> dict:
    return case(cal, "check", {"ends": ends, "rows": list(rows)})


def lab(label, start, end) -> dict:
    return {"label": label, "start": start, "end": end}


def co(level, year, index, start, end) -> dict:
    return {"level": level, "year": year, "index": index, "start": start, "end": end}


def nrf_vector() -> dict:
    defn = nrf_definition()
    cal = Calendar(defn)
    ok = lab("FY2023", "2023-01-29", "2024-02-03")
    cases = [validate_case(defn)]
    # NRF fiscal 2023 is the 53-week year 2023-01-29..2024-02-03; its fourth quarter starts on 2023-10-29.
    cases += [
        ck(cal, "inclusive", ok, co("year", 2023, None, "2023-01-29", "2024-02-03"), co("quarter", 2023, 4, "2023-10-29", "2024-02-03"),
           co("period", 2023, 12, "2023-12-31", "2024-02-03"), co("week", 2023, 53, "2024-01-28", "2024-02-03")),
        ck(cal, "exclusive", lab("FY2023", "2023-01-29", "2024-02-04"), co("quarter", 2023, 4, "2023-10-29", "2024-02-04"),
           co("week", 2023, 53, "2024-01-28", "2024-02-04")),
        # The other convention: the same dates are a day out.
        ck(cal, "exclusive", ok),
        ck(cal, "inclusive", lab("FY2023", "2023-01-29", "2024-02-04")),
        # Near misses: a start or end a day out, a 52-week year, the dates of the next year, and an end before the start.
        ck(cal, "inclusive", lab("FY2023", "2023-01-28", "2024-02-03"), lab("FY2023", "2023-01-29", "2024-02-02"),
           lab("FY2023", "2023-01-29", "2024-01-27"), lab("FY2023", "2024-02-04", "2025-02-01"), lab("FY2023", "2024-02-03", "2023-01-29")),
        # Names that denote no period, beside one that does. Nothing close is suggested.
        ck(cal, "inclusive", lab("fy2023", "2023-01-29", "2024-02-03"), lab("FY 2023", "2023-01-29", "2024-02-03"), lab("", "2023-01-29", "2024-02-03"),
           co("week", 2022, 53, "2023-01-22", "2023-01-28"), co("quarter", 2023, 0, "2023-10-29", "2024-02-03"),
           co("quarter", 2023, -1, "2023-10-29", "2024-02-03"), co("quarter", 2023, 2**40, "2023-10-29", "2024-02-03"),
           co("year", 12000, None, "2023-01-29", "2024-02-03"), co("year", 2**40, None, "2023-01-29", "2024-02-03"),
           co("quarter", 12000, None, "2023-01-29", "2024-02-03"), ok),
        ck(cal, "inclusive"),
        # null is the same as leaving a key out, and other keys are ignored.
        ck(cal, "inclusive", {**ok, "level": None, "year": None, "revenue": 12.5}, {**co("quarter", 2023, 4, "2023-10-29", "2024-02-03"), "label": None}),
    ]
    cases += [
        ck(cal, None, ok),
        ck(cal, "last_day", ok),
        case(cal, "check", {"ends": "inclusive"}),
        case(cal, "check", {"rows": [ok]}),
        case(cal, "check", {"ends": "inclusive", "rows": ok}),
        ck(cal, "inclusive", ok, "FY2023"),
        ck(cal, "inclusive", {"start": "2023-01-29", "end": "2024-02-03"}),
        ck(cal, "inclusive", {**ok, "level": "year", "year": 2023}),
        ck(cal, "inclusive", lab(2023, "2023-01-29", "2024-02-03")),
        ck(cal, "inclusive", co("month", 2023, 1, "2023-01-29", "2024-02-03")),
        ck(cal, "inclusive", co("quarter", "2023", 4, "2023-10-29", "2024-02-03")),
        ck(cal, "inclusive", co("quarter", None, 4, "2023-10-29", "2024-02-03")),
        ck(cal, "inclusive", co("quarter", 2023, "4", "2023-10-29", "2024-02-03")),
        ck(cal, "inclusive", co("quarter", 2023, None, "2023-10-29", "2024-02-03")),
        ck(cal, "inclusive", co("year", 2023, 1, "2023-01-29", "2024-02-03")),
        ck(cal, "inclusive", ok, {"label": "FY2023", "end": "2024-02-03"}),
        ck(cal, "inclusive", ok, {"label": "FY2023", "start": "2023-01-29"}),
        ck(cal, "inclusive", ok, lab("FY2023", "2023-02-29", "2024-02-03")),
        ck(cal, "inclusive", ok, lab("FY2023", "2023-01-29", "2024-02-03T00:00:00")),
        ck(cal, "inclusive", ok, lab("nope", "2023-01-29", 20240203)),
    ]
    desc = (
        "check on the NRF 4-5-4 calendar around fiscal 2023, the 53-week year 2023-01-29..2024-02-03: exact matches by label and by "
        "coordinates with inclusive and exclusive ends, the same dates under the other convention, near misses of the start and end, names that "
        "denote no period (another letter case, a space, week 53 of a 52-week year, indexes and years out of range), no rows, null and extra "
        "keys, and argument errors with the path of the row."
    )
    return vector("check-nrf", desc, oracle_source(CHECKED), defn, cases)


def ambiguous_vector() -> dict:
    defn = fixed_date(4, 1, "monday", naming({
        "fy": scheme("start", {"year": "{yyyy}-{yy_next}", "quarter": "Q{q} {yyyy}-{yy_next}"}),
        "ay": scheme("start", {"year": "{yyyy}-{yy_next}"}, offset=1),
    }, default="fy"))
    cal = Calendar(defn)
    cases = [
        validate_case(defn),
        ck(cal, "inclusive", lab("2025-26", "2025-04-01", "2026-03-31"), lab("2025-26", "2020-01-01", "2020-01-01"),
           lab("Q1 2025-26", "2025-04-01", "2025-06-30"), lab("2025-27", "2025-04-01", "2026-03-31"),
           co("year", 2025, None, "2025-04-01", "2026-03-31")),
        ck(cal, "exclusive", lab("2025-26", "2025-04-01", "2026-04-01")),
    ]
    desc = (
        "check with two schemes that share a year template: '2025-26' names fiscal 2025 under fy and fiscal 2024 under ay (offset 1). The row is "
        "ambiguous with both candidates even when its dates are exactly one candidate's. The quarter's label and the year's coordinates are not ambiguous."
    )
    return vector("check-ambiguous-label", desc, oracle_source(CHECKED), defn, cases)


def candidate_limit_vector() -> dict:
    # Each scheme reads '2020-01' at four levels, so 32 schemes give 128 candidates a row: 781 rows have 99,968 and 782 have 100,096.
    templates = {"year": "{yyyy}-01", "quarter": "{yyyy}-0{q}", "period": "{yyyy}-{pp}", "week": "{yyyy}-{ww}"}
    defn = fixed_date(4, 1, "monday", naming({f"s{i}": scheme("start", templates, offset=i) for i in range(32)}, default="s0"))
    cal = Calendar(defn)
    row = lab("2020-01", "2020-04-01", "2021-03-31")
    assert len(cal.check("inclusive", [row])["rows"][0]["candidates"]) == 128
    cases = [validate_case(defn), ck(cal, "inclusive", *[row] * 782), ck(cal, "inclusive", *[row] * 782, "not a row")]
    desc = (
        "check with 32 schemes that each read '2020-01' as a year, a quarter, a period and a week. 782 rows have 100,096 candidates, over the limit "
        "of 100,000 for one call: INVALID_ARGUMENT at rows. A row that cannot be read after that point is not reported, because rows are read in order."
    )
    return vector("check-candidate-limit", desc, oracle_source(CHECKED), defn, cases)


def special_vector() -> dict:
    defn = sap_definition()
    cal = checked_calendar(defn)
    cases = [
        validate_case(defn),
        ck(cal, "exclusive", co("period", 2024, 13, "2025-04-01", "2025-04-01"), co("period", 2024, 12, "2025-03-01", "2025-04-01"),
           co("period", 2024, 13, "2025-03-01", "2025-04-01"), co("period", 2024, 17, "2025-04-01", "2025-04-01")),
        ck(cal, "inclusive", co("period", 2024, 13, "2025-04-01", "2025-03-31"), co("period", 2024, 13, "2025-04-01", "2025-04-01")),
    ]
    desc = (
        "ILLUSTRATIVE: fiscal months from 1 April with four special periods of zero days. A special period starts and ends on the day after the year, "
        "so its inclusive end is the day before its start."
    )
    return vector("check-special-periods", desc, oracle_source(CHECKED), defn, cases)


def history_vector() -> dict:
    defn = oct_to_apr_definition("start")
    cal = checked_calendar(defn)
    cases = [
        validate_case(defn),
        ck(cal, "inclusive", co("year", 2024, None, "2024-10-01", "2026-03-31"), co("year", 2024, None, "2024-10-01", "2025-09-30"),
           co("quarter", 2024, 6, "2026-01-01", "2026-03-31"), co("year", 2025, None, "2025-04-01", "2026-03-31"),
           co("year", 2026, None, "2026-04-01", "2027-03-31"), lab("FY 2024-26", "2024-10-01", "2026-03-31")),
    ]
    desc = (
        "ILLUSTRATIVE: October to September years until an eighteen-month transition 2024-10-01..2026-03-31, then April to March. A row that gives "
        "the transition twelve months is a mismatch, and the skipped number 2025 is unknown (PERIOD_NOT_FOUND)."
    )
    return vector("check-history", desc, oracle_source(CHECKED), defn, cases)


def build() -> list[dict]:
    return [nrf_vector(), ambiguous_vector(), candidate_limit_vector(), special_vector(), history_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
