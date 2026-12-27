# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Vectors for the `anchored` subdivision and RULE_CONFLICT (fiscalclock 0.3.0, ADR-0033).

The broadcast-calendar vectors come from fiscal_oracle.py, and the generator asserts that the oracle's month lengths for
2020 to 2031 equal check C10 of research/verification/verify_claims.py. The Care.com vector expects RULE_CONFLICT with
every conflicting year; the oracle's list is asserted to have the count and SHA-256 that check C23 prints.
"""

from __future__ import annotations

import hashlib

from fiscal_oracle import Calendar, iso, parse_iso
from history_vectors import checked_calendar, entry, with_history
from oracle_vectors import label_cases, locate_cases, oracle_source, structure_cases, year_cases
from vectorlib import case, coords, naming, scheme, source, validate_case, vector

CHECKED = (
    "fiscal_oracle.py: Rule.anchored_starts, which walks day by day to each target date, and RULE_CONFLICT in Rule.anchored_errors; "
    "the broadcast month lengths for 2020-2031 equal check C10 of research/verification/verify_claims.py (asserted)"
)
TEMPLATES = {"year": "BY{yyyy}", "quarter": "BY{yyyy} Q{q}", "period": "BY{yyyy} M{pp}", "week": "BY{yyyy} W{ww}"}
SHAPE = (
    "Every period ends on a week end, so 'weeks' is set for every period; a 53-week year's extra week falls in whichever period "
    "its anchors make longer, and has_extra_week is false everywhere. Weeks nest in periods."
)

# Check C10 in research/verification/expected_output.txt: broadcast month lengths in weeks.
C10 = {
    2020: "4-4-5-4-5-4-4-5-4-4-5-4", 2021: "5-4-4-4-5-4-4-5-4-5-4-4", 2022: "5-4-4-4-5-4-5-4-4-5-4-4",
    2023: "5-4-4-5-4-4-5-4-4-5-4-5", 2024: "4-4-5-4-4-5-4-4-5-4-4-5", 2025: "4-4-5-4-4-5-4-5-4-4-5-4",
    2026: "4-4-5-4-5-4-4-5-4-4-5-4", 2027: "5-4-4-4-5-4-4-5-4-5-4-4", 2028: "5-4-4-5-4-4-5-4-4-5-4-5",
    2029: "4-4-4-5-4-4-5-4-5-4-4-5", 2030: "4-4-5-4-4-5-4-4-5-4-4-5", 2031: "4-4-5-4-4-5-4-5-4-4-5-4",
}
# Check C23: the number of conflicting years and the first 16 hex digits of the SHA-256 of their list.
C23 = (4275, "ed93141b4e859169")


def week_year(month, day, rule, starts_on, sub: dict, names: dict, edge: str = "end") -> dict:
    return {
        "spec_version": 1,
        "year": {"type": "week_based", "anchor": {"month": month, "day": day, "rule": rule, "edge": edge}},
        "week": {"starts_on": starts_on, "numbering": "contains_start"},
        "subdivision": sub,
        "naming": names,
    }


def broadcast_subdivision() -> dict:
    return {"type": "anchored", "months": list(range(1, 13)), "anchor": {"day": "last", "rule": "last"}, "quarters": [3, 3, 3, 3]}


def broadcast_definition() -> dict:
    return week_year(12, "last", "last", "monday", broadcast_subdivision(), naming({"bc": scheme("end", TEMPLATES)}))


def check_c10(cal: Calendar) -> None:
    for y, weeks in C10.items():
        k = cal.key_for_scheme_number(y, cal.default_scheme)
        got = "-".join(str(sp.weeks) for sp in cal.spans(k, "period"))
        assert got == weeks, (y, got, weeks)


def operation_cases(cal: Calendar, years, dates) -> list[dict]:
    first = years[0]
    k = cal.key_for_scheme_number(first, cal.default_scheme)
    n_periods, n_weeks = cal.count(k, "period"), cal.count(k, "week")
    cases = year_cases(cal, years) + structure_cases(cal, years, levels=("quarter", "period"))
    cases += locate_cases(cal, dates)
    nav = [
        ("parent", {"period": coords("week", first, n_weeks)}),
        ("children", {"period": coords("quarter", first, 1), "level": "week"}),
        ("children", {"period": coords("period", first, n_periods), "level": "week"}),
        ("shift", {"period": coords("period", first, n_periods), "n": 1}),
        ("shift", {"period": coords("week", first, 1), "n": -1}),
    ]
    cases += [case(cal, op, args) for op, args in nav]
    cases += label_cases(cal, [coords("quarter", first, 1), coords("period", first, n_periods), coords("week", first, n_weeks)])
    cases.append(case(cal, "dimension", {"start": dates[0], "end_exclusive": dates[-1]}))
    return cases


TVB = (
    "\"The standard broadcast week starts on Monday and ends on Sunday. The standard broadcast month ends on the last Sunday of the "
    "calendar month.\" (TVB, Broadcast Calendar & Nielsen Survey Dates, claim E005 in research/evidence/claims.json). The year ends with "
    "the December broadcast month."
)


def broadcast_vector() -> dict:
    defn = broadcast_definition()
    cal = checked_calendar(defn)
    check_c10(cal)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2029, 2023, 2024],
                             ["2028-12-25", "2029-01-28", "2029-01-29", "2029-03-25", "2029-09-30", "2029-12-30", "2029-12-31", "2030-01-28"])
    desc = (
        "The broadcast calendar as data: a week_based year ending on the last Sunday of December, weeks from Monday, and an anchored "
        "subdivision whose twelve periods end on the last Sunday of each calendar month (ADR-0033). Years are numbered by their end. "
        "Expected results come from the oracle, whose month lengths for 2020-2031 equal check C10; 2029 has quarters of 12, 13, 14 and "
        "13 weeks (C13) and 2023 has 53 weeks. " + SHAPE
    )
    return vector("anchored-broadcast", desc, oracle_source(CHECKED + ". Rule as published: " + TVB), defn, cases)


def history_vector() -> dict:
    """A 4-4-5 week_pattern regime under the broadcast year anchor, then the anchored broadcast rule from 2024."""
    base = broadcast_definition()
    base["subdivision"] = {"type": "week_pattern", "periods": [4, 4, 5] * 4, "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}}
    defn = with_history(base, entry("2024-01-01", base["year"], broadcast_subdivision()))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2024, 2023], ["2023-12-31", "2024-01-01", "2024-01-28", "2024-01-29", "2024-12-29", "2024-12-30"])
    desc = (
        "ILLUSTRATIVE: the broadcast year anchor with a fixed 4-4-5 week_pattern until a history entry from 2024-01-01 switches to the "
        "anchored broadcast subdivision of anchored-broadcast. Invented history. " + SHAPE
    )
    return vector("anchored-history", desc, oracle_source(CHECKED), defn, cases)


def quarter_vector() -> dict:
    """Four periods, one per quarter, each ending on the Saturday nearest the quarter's last day, under a consistent year anchor."""
    sub = {"type": "anchored", "months": [3, 6, 9, 12], "anchor": {"day": "last", "rule": "nearest"}, "quarters": [1, 1, 1, 1]}
    defn = week_year(12, "last", "nearest", "sunday", sub, naming({"fy": scheme("majority", {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"})}))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    cases += operation_cases(cal, [2025, 2026, 2027], ["2025-12-28", "2026-01-03", "2026-01-04", "2026-03-28", "2026-03-29", "2027-01-02"])
    desc = (
        "ILLUSTRATIVE: Care.com's quarter rule (the Saturday nearest the last day of March, June, September and December) with a year "
        "anchor that agrees with it in every year (the Saturday nearest 31 December), so the definition is valid. Compare "
        "care-com-10q-rule-conflict, whose year anchor disagrees. " + SHAPE
    )
    return vector("anchored-quarters-nearest", desc, oracle_source(CHECKED), defn, cases)


def first_year_conflict_vector() -> dict:
    """RULE_CONFLICT in the first supported fiscal year, whose anchor date is in December of the year before year 1."""
    sub = {"type": "anchored", "months": [3, 6, 9, 12], "anchor": {"day": "last", "rule": "last"}, "quarters": [1, 1, 1, 1]}
    names = naming({"fy": scheme("majority", {"year": "FY{yyyy}"})})
    defn = week_year(12, "last", "nearest", "wednesday", sub, names, edge="start")
    errors = Calendar(defn).change_errors()
    assert [(e.code, e.path) for e in errors] == [("RULE_CONFLICT", "subdivision.anchor")]
    years = errors[0].details["years"]
    # The Gregorian calendar repeats every 146097 days, a whole number of weeks, so the same year 400 years later conflicts too.
    twin = {k: iso(parse_iso(v) + 146097) for k, v in years[0].items()}
    assert years[0]["start"] == "0001-01-03" and twin in years
    desc = (
        "ILLUSTRATIVE: a year that starts on the Wednesday nearest 31 December and quarters that end on the last Tuesday of March, June, "
        "September and December, which disagree in some years. The first supported fiscal year starts on 0001-01-03, from a target date in "
        "December of the year before year 1, and it conflicts, so details must list it first."
    )
    checked = (
        "fiscal_oracle.py: Rule.anchored_errors, over every fiscal year from 0001-01-02 to 9999-12-30; the generator asserts that the "
        "first listed year has a twin 146097 days later in the list"
    )
    expect = [{"code": "RULE_CONFLICT", "path": "subdivision.anchor", "details": {"years": years}}]
    return vector("anchored-rule-conflict-first-year", desc, oracle_source(checked), defn,
                  [{"op": "validate", "args": {}, "expect_error": expect}])


CARE_URL = "https://www.sec.gov/Archives/edgar/data/1412270/000141227019000039/fy19q210-q.htm"


def care_com_definition() -> dict:
    sub = {"type": "anchored", "months": [3, 6, 9, 12], "anchor": {"day": "last", "rule": "nearest"}, "quarters": [1, 1, 1, 1]}
    return week_year(12, "last", "last", "sunday", sub, naming({"fy": scheme("end", {"year": "FY{yyyy}"})}))


def care_com_vector() -> dict:
    defn = care_com_definition()
    errors = Calendar(defn).change_errors()
    assert [(e.code, e.path) for e in errors] == [("RULE_CONFLICT", "subdivision.anchor")]
    years = errors[0].details["years"]
    lines = "\n".join(f"{y['start']} {y['end_exclusive']} {y['subdivision_end_exclusive']}" for y in years)
    assert (len(years), hashlib.sha256(lines.encode()).hexdigest()[:16]) == C23, (len(years), hashlib.sha256(lines.encode()).hexdigest()[:16])
    assert {"start": "2024-12-29", "end_exclusive": "2025-12-28", "subdivision_end_exclusive": "2026-01-04"} in years
    assert iso(parse_iso(years[-1]["start"])) == "9998-12-27" and years[-1]["subdivision_end_exclusive"] is None
    citation = (
        "Care.com's fiscal 2019 Form 10-Q: the fiscal year ends on \"the Saturday in December closest and prior to "
        "December 31\", and quarters end \"on the Saturday that falls closest to the last day of the third month\" (claims E014 and E015 in "
        "research/evidence/claims.json). The same filing reports the change \"from a 52 or 53 week fiscal year to a calendar year\", (claim E016), so "
        "these are the rules as written, not Care.com's current calendar."
    )
    checked = (
        "Quotes checked against the filing (research/evidence/check_quotes.py). The year anchor encodes the inclusive reading of D11 "
        "(on or before 31 December), as ADR-0033 decides. Every conflicting year in details is asserted to have the count and SHA-256 that "
        "check C23 of research/verification/verify_claims.py prints, and fiscal_oracle.py computes the same list"
    )
    desc = (
        "Care.com's year rule and quarter rule as written, which give different fourth-quarter ends in some years (check C16, contradiction "
        "D11), so validation reports RULE_CONFLICT at subdivision.anchor with every conflicting fiscal year from 0001-01-02 to 9999-12-30 "
        "in details, identified by dates. Tests the rules as written under the inclusive reading. In the last year the quarter rule's end "
        "falls after 9999-12-31, so its subdivision_end_exclusive is null."
    )
    expect = [{"code": "RULE_CONFLICT", "path": "subdivision.anchor", "details": {"years": years}}]
    return vector("care-com-10q-rule-conflict", desc, source("cited", citation, checked, CARE_URL), defn,
                  [{"op": "validate", "args": {}, "expect_error": expect}])


def build() -> list[dict]:
    return [broadcast_vector(), history_vector(), quarter_vector(), first_year_conflict_vector()]


def cited() -> list[dict]:
    return [care_com_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build, "cited": cited}
