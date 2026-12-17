# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Error vectors: invalid definitions (expected codes read from the spec) and runtime errors."""

from __future__ import annotations

import copy
from datetime import date

import anchored_vectors
import history_vectors as hv
import table_vectors as tv
from fiscal_oracle import Calendar, iso
from oracle_vectors import iso_definition, nrf_definition
from vectorlib import case, coords, fixed_date, naming, scheme, source, validate_case, vector, week_based, year_args

SPEC = "spec/definition-v1.md"
SPEC_BASE = "https://github.com/Karthik-beta/fiscalclock/blob/main/spec/"
DEFINITION_URL = SPEC_BASE + "definition-v1.md"
CATALOGUE_URL = SPEC_BASE + "api-v1.md#error-catalogue"
YEAR_NUMBERS_URL = SPEC_BASE + "definition-v1.md#year-numbers-must-be-unique"
CHECKED = "Manual reading of spec/definition-v1.md and spec/api-v1.md, 2026-10-31"
RUNTIME_CHECKED = (
    "Manual reading of spec/api-v1.md, 2026-10-31; conformance/generators/fiscal_oracle.py computes each case "
    "and the generator asserts that its error code equals the one read from the spec"
)


def fixed_base() -> dict:
    return fixed_date(1, 1, "monday", naming({"fy": scheme("start", {"year": "FY{yyyy}"})}))


def edit(base: dict, fn) -> dict:
    d = copy.deepcopy(base)
    fn(d)
    return d


def _key(container, key: str):
    """A dotted-path segment: a list index when the container is a list, otherwise an object key."""
    return int(key) if isinstance(container, list) else key


def setp(path: str, value):
    def fn(d):
        *head, last = path.split(".")
        for key in head:
            d = d[_key(d, key)]
        d[_key(d, last)] = value
    return fn


def delp(path: str):
    def fn(d):
        *head, last = path.split(".")
        for key in head:
            d = d[_key(d, key)]
        del d[_key(d, last)]
    return fn


def both(*fns):
    def fn(d):
        for f in fns:
            f(d)
    return fn


nrf = nrf_definition()
fixed = fixed_base()
calendar_months_in_week_based = {"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3]}
week_pattern_in_fixed = {"type": "week_pattern", "periods": [4, 5, 4] * 4, "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}}

# (name, definition, expected error(s), paraphrase of the spec rule the expectation comes from)
INVALID = [
    ("invalid-json-not-object", [1, 2], {"code": "INVALID_JSON", "path": ""}, "api-v1 catalogue: INVALID_JSON when the definition is not valid JSON or not an object; path '' means the whole input"),
    ("unknown-field", edit(nrf, setp("week.color", "blue")), {"code": "UNKNOWN_FIELD", "path": "week.color"}, "Unknown fields at any level are rejected with UNKNOWN_FIELD"),
    ("unknown-template-level", edit(nrf, setp("naming.schemes.nrf.templates.month", "{yyyy}")), {"code": "UNKNOWN_FIELD", "path": "naming.schemes.nrf.templates.month"}, "templates: Unknown keys are UNKNOWN_FIELD"),
    ("missing-field", edit(nrf, delp("week")), {"code": "MISSING_FIELD", "path": "week"}, "A missing required field is rejected with MISSING_FIELD"),
    ("invalid-type", edit(nrf, setp("subdivision.extra_week.period", "12")), {"code": "INVALID_TYPE", "path": "subdivision.extra_week.period"}, "A value of the wrong JSON type is rejected with INVALID_TYPE"),
    ("invalid-value-anchor-day-29", edit(nrf, setp("year.anchor.day", 29)), {"code": "INVALID_VALUE", "path": "year.anchor.day"}, "anchor.day above 28 is rejected with INVALID_VALUE"),
    ("invalid-value-anchor-month-13", edit(nrf, setp("year.anchor.month", 13)), {"code": "INVALID_VALUE", "path": "year.anchor.month"}, "Month values are integers 1-12"),
    ("invalid-value-weekday-case", edit(nrf, setp("week.starts_on", "Sunday")), {"code": "INVALID_VALUE", "path": "week.starts_on"}, "Weekday values are the lower-case English names"),
    ("invalid-value-short-month-unused", edit(fixed, setp("year.short_month", "clamp")), {"code": "INVALID_VALUE", "path": "year.short_month"}, "short_month when start.day <= 28 is rejected with INVALID_VALUE"),
    ("invalid-value-periods-length", edit(nrf, both(setp("subdivision.periods", [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 9]), setp("subdivision.quarters", [3, 3, 3, 2]), setp("subdivision.extra_week.period", 11))), {"code": "INVALID_VALUE", "path": "subdivision.periods"}, "periods: Any other length (than 12 or 13) is INVALID_VALUE"),
    ("invalid-value-scheme-name", edit(fixed, setp("naming", {"default": "FY", "schemes": {"FY": {"year_number": "start", "templates": {"year": "FY{yyyy}"}}}})), {"code": "INVALID_VALUE", "path": "naming.schemes.FY"}, "Scheme names match ^[a-z][a-z0-9_]{0,31}$, otherwise INVALID_VALUE"),
    ("invalid-value-empty-schemes", edit(fixed, setp("naming.schemes", {})), [{"code": "DEFAULT_SCHEME_MISSING", "path": "naming.default"}, {"code": "INVALID_VALUE", "path": "naming.schemes"}], "schemes must not be empty (INVALID_VALUE) and default must be a key of schemes (DEFAULT_SCHEME_MISSING); validation reports every error sorted by path then code"),
    ("invalid-value-century-pivot", edit(fixed, setp("naming.schemes.fy.century_pivot", 99)), {"code": "INVALID_VALUE", "path": "naming.schemes.fy.century_pivot"}, "century_pivot is an integer 100-9999"),
    ("unsupported-spec-version", edit(nrf, setp("spec_version", 2)), {"code": "UNSUPPORTED_SPEC_VERSION", "path": "spec_version"}, "A higher value is rejected with UNSUPPORTED_SPEC_VERSION"),
    ("unsupported-feature-first-full", edit(nrf, setp("week.numbering", "first_full")), {"code": "UNSUPPORTED_FEATURE", "path": "week.numbering"}, "first_full is reserved and rejected with UNSUPPORTED_FEATURE"),
    ("unsupported-feature-standalone", edit(nrf, setp("subdivision.extra_week.standalone", True)), {"code": "UNSUPPORTED_FEATURE", "path": "subdivision.extra_week.standalone"}, "extra_week.standalone is reserved for 0.2"),
    ("unsupported-combination-calendar-months", edit(nrf, setp("subdivision", calendar_months_in_week_based)), {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.type"}, "calendar_months inside a week_based year is rejected with UNSUPPORTED_COMBINATION"),
    ("weeks-sum-mismatch", edit(nrf, setp("subdivision.periods", [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 4, 4])), {"code": "WEEKS_SUM_MISMATCH", "path": "subdivision.periods"}, "periods must sum to 52, otherwise WEEKS_SUM_MISMATCH"),
    ("quarters-sum-mismatch-week-pattern", edit(nrf, setp("subdivision.quarters", [3, 3, 3, 4])), {"code": "QUARTERS_SUM_MISMATCH", "path": "subdivision.quarters"}, "quarters must sum to the length of periods, otherwise QUARTERS_SUM_MISMATCH"),
    ("quarters-sum-mismatch-calendar-months", edit(fixed, setp("subdivision.quarters", [4, 4, 3])), {"code": "QUARTERS_SUM_MISMATCH", "path": "subdivision.quarters"}, "calendar_months quarters must sum to 12, otherwise QUARTERS_SUM_MISMATCH"),
    ("extra-week-missing", edit(nrf, delp("subdivision.extra_week")), {"code": "EXTRA_WEEK_MISSING", "path": "subdivision.extra_week"}, "extra_week missing is EXTRA_WEEK_MISSING"),
    ("extra-week-out-of-range-high", edit(nrf, setp("subdivision.extra_week.period", 13)), {"code": "EXTRA_WEEK_OUT_OF_RANGE", "path": "subdivision.extra_week.period"}, "extra_week.period outside 1..length of periods is EXTRA_WEEK_OUT_OF_RANGE"),
    ("extra-week-out-of-range-zero", edit(nrf, setp("subdivision.extra_week.period", 0)), {"code": "EXTRA_WEEK_OUT_OF_RANGE", "path": "subdivision.extra_week.period"}, "extra_week.period outside 1..length of periods is EXTRA_WEEK_OUT_OF_RANGE"),
    ("short-month-policy-missing", edit(fixed, both(setp("year.start.day", 31), setp("subdivision.month_start_day", 31))), {"code": "SHORT_MONTH_POLICY_MISSING", "path": "year.short_month"}, "start.day >= 29 without short_month is rejected with SHORT_MONTH_POLICY_MISSING"),
    ("subdivision-year-mismatch", edit(fixed, setp("subdivision.month_start_day", 6)), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": "subdivision.month_start_day"}, "month_start_day must equal year.start.day, otherwise SUBDIVISION_YEAR_MISMATCH"),
    ("default-scheme-missing", edit(fixed, setp("naming.default", "ay")), {"code": "DEFAULT_SCHEME_MISSING", "path": "naming.default"}, "default must be a key of schemes, otherwise DEFAULT_SCHEME_MISSING"),
    ("invalid-template-no-year", edit(fixed, setp("naming.schemes.fy.templates.year", "FY")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "Every template must contain {yyyy} or {yy}, otherwise INVALID_TEMPLATE"),
    ("invalid-template-yy-next-alone", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yy_next}")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "Every template must contain {yyyy} or {yy}; {yy_next} alone is not enough, otherwise INVALID_TEMPLATE"),
    ("invalid-template-unknown-placeholder", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yyyy}{mm}")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "An unknown placeholder is INVALID_TEMPLATE"),
    ("invalid-template-unbalanced", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yyyy")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "An unbalanced brace is INVALID_TEMPLATE"),
    ("invalid-template-misplaced", edit(fixed, setp("naming.schemes.fy.templates.period", "FY{yyyy} Q{q}")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.period"}, "A placeholder used outside the levels shown ({q} only in quarter) is INVALID_TEMPLATE"),
    ("century-pivot-missing", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yy}")), {"code": "CENTURY_PIVOT_MISSING", "path": "naming.schemes.fy.century_pivot"}, "A template that contains {yy} but not {yyyy} needs century_pivot, otherwise CENTURY_PIVOT_MISSING"),
    ("century-pivot-missing-yy-next", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yy}-{yy_next}")), {"code": "CENTURY_PIVOT_MISSING", "path": "naming.schemes.fy.century_pivot"}, "A template that contains {yy} but not {yyyy} needs century_pivot, otherwise CENTURY_PIVOT_MISSING"),
]


# Rules that only the API catalogue states; the definition spec does not mention them.
CATALOGUE_ONLY = {"invalid-json-not-object"}


def invalid_definition_vectors() -> list[dict]:
    out = []
    for name, defn, expected, rule in INVALID:
        desc = f"Invalid definition. Spec rule, paraphrased: {rule}. Only code and path are asserted."
        if name in CATALOGUE_ONLY:
            src = source("errors", "spec/api-v1.md error catalogue", CHECKED, CATALOGUE_URL)
        else:
            src = source("errors", f"{SPEC} / spec/api-v1.md error catalogue", CHECKED, DEFINITION_URL)
        out.append(vector(f"definition-{name}", desc, src, defn, [{"op": "validate", "args": {}, "expect_error": expected}]))
    return out


def naming_error_vectors() -> list[dict]:
    """YEAR_NUMBER_COLLISION and MAJORITY_TIE: the code comes from the oracle's scan of the supported range, the path from api-v1.md."""
    iso_2018, iso_2019 = date.fromisocalendar(2018, 1, 1), date.fromisocalendar(2019, 1, 1)
    assert (iso_2018, iso_2019) == (date(2018, 1, 1), date(2018, 12, 31))
    assert (date.fromisocalendar(2017, 1, 1), date.fromisocalendar(2018, 1, 1)) == (date(2017, 1, 2), date(2018, 1, 1))
    rows = [
        ("year-number-collision-iso-start", iso_definition("start"), "YEAR_NUMBER_COLLISION", "naming.schemes.iso.year_number",
         "ISO 8601 week years numbered by 'start'. date.fromisocalendar() gives ISO 2018 starting 2018-01-01 and ISO 2019 starting "
         "2018-12-31, so both get the number 2018 (the spec's own example)."),
        ("year-number-collision-iso-end", iso_definition("end"), "YEAR_NUMBER_COLLISION", "naming.schemes.iso.year_number",
         "ISO 8601 week years numbered by 'end'. ISO 2016 ends 2017-01-01 and ISO 2017 ends 2017-12-31, so both get the number 2017."),
        ("majority-tie-fixed-jul-2", fixed_date(7, 2, "monday", naming({"fy": scheme("majority", {"year": "FY{yyyy}"})})), "MAJORITY_TIE", "naming.schemes.fy.year_number",
         "Fixed-date year starting 2 July, numbered by 'majority'. A year that contains 29 February has 366 days, 183 from 2 July to "
         "31 December and 183 after, so no calendar year holds more than half."),
        ("majority-tie-week-based-jul-1", week_based("start", 7, 1, "nearest", "sunday", [4] * 13, [3, 3, 3, 4], 13, naming({"fy": scheme("majority", {"year": "FY{yyyy}"})})), "MAJORITY_TIE", "naming.schemes.fy.year_number",
         "Week-based year starting on the Sunday nearest 1 July, numbered by 'majority'. A 364-day year that starts on 3 July has "
         "182 days in each calendar year."),
    ]
    src = source("errors", "spec/definition-v1.md, Year numbers must be unique; path from spec/api-v1.md, Paths for common errors",
                 "conformance/generators/fiscal_oracle.py Calendar.naming_errors scans every fiscal year in the supported range; code and path asserted by the generator",
                 YEAR_NUMBERS_URL)
    out = []
    for name, defn, code, path, why in rows:
        c = case(Calendar(defn), "validate", {})
        # These files predate the spec's rule for details.years (0.2.0) and keep asserting code and path only.
        c["expect_error"].pop("details", None)
        assert c.get("expect_error") == {"code": code, "path": path}, (name, c)
        desc = f"Invalid definition. {why} Only code and path are asserted; details.years is not, because the spec only says it lists the first affected years."
        out.append(vector(f"definition-{name}", desc, src, defn, [c]))
    return out


def runtime(cal: Calendar, op: str, args: dict, code: str) -> dict:
    c = case(cal, op, args)
    assert "expect_error" in c and c["expect_error"]["code"] == code, (op, args, c)
    return c


def runtime_vectors() -> list[dict]:
    src = source("errors", "spec/api-v1.md error catalogue and conventions; expected values computed by conformance/generators/fiscal_oracle.py", RUNTIME_CHECKED, CATALOGUE_URL)
    out = []

    cal = Calendar(nrf)
    cases = [validate_case(nrf)]
    for d in ("2023-02-29", "2023-2-01", "2023-01-05T00:00:00", "20230105", "0000-06-15", "2023-13-01", " 2023-01-05", "2023-01-05Z"):
        cases.append(runtime(cal, "locate", {"date": d}, "INVALID_DATE"))
    cases += [
        runtime(cal, "period", {"level": "quarter", "year": 2023, "index": 5}, "PERIOD_NOT_FOUND"),
        runtime(cal, "period", {"level": "period", "year": 2023, "index": 13}, "PERIOD_NOT_FOUND"),
        runtime(cal, "period", {"level": "week", "year": 2024, "index": 53}, "PERIOD_NOT_FOUND"),
        runtime(cal, "period", {"level": "week", "year": 2024, "index": 0}, "PERIOD_NOT_FOUND"),
        runtime(cal, "shift", {"period": coords("week", 2024, 53), "n": 1}, "PERIOD_NOT_FOUND"),
        runtime(cal, "period", {"level": "month", "year": 2023, "index": 1}, "INVALID_ARGUMENT"),
        runtime(cal, "parent", {"period": coords("year", 2023)}, "INVALID_ARGUMENT"),
        runtime(cal, "shift", {"period": coords("week", 2023, 1), "n": 1.5}, "INVALID_ARGUMENT"),
        runtime(cal, "children", {"period": coords("year", 2023), "level": "day"}, "INVALID_ARGUMENT"),
        runtime(cal, "format", {"period": coords("year", 2023), "scheme": "nope"}, "SCHEME_NOT_FOUND"),
        runtime(cal, "parse", {"label": "FY2023 X1"}, "LABEL_NOT_RECOGNISED"),
        runtime(cal, "parse", {"label": ""}, "LABEL_NOT_RECOGNISED"),
        runtime(cal, "dimension", {"start": "2024-13-01", "end_exclusive": "2024-02-07"}, "INVALID_DATE"),
        runtime(cal, "dimension", {"start": "2024-02-07", "end_exclusive": "2024-02-06"}, "INVALID_ARGUMENT"),
        runtime(cal, "dimension", {"start": "2000-01-01", "end_exclusive": iso(date(2000, 1, 1).toordinal() + 146_098)}, "INVALID_ARGUMENT"),
        runtime(cal, "dimension_csv", {"start": "2024-02-07", "end_exclusive": "2024-02-06"}, "INVALID_ARGUMENT"),
    ]
    desc = (
        "Runtime errors on the NRF 4-5-4 definition: malformed dates (including year 0000, a time suffix and a zone suffix), missing periods, "
        "bad arguments, unknown scheme, unrecognised labels, and dimension ranges with start after end_exclusive or longer than 146,097 days "
        "(INVALID_ARGUMENT at end_exclusive, from the api-v1.md table \"Paths for common errors\")."
    )
    out.append(vector("runtime-nrf", desc, src, nrf, cases))

    jan = fixed_date(1, 1, "monday", naming({"cal": scheme("start", {"year": "{yyyy}", "quarter": "{yyyy}-Q{q}"}), "be": scheme("start", {"year": "BE {yyyy}"}, offset=543)}))
    cal = Calendar(jan)
    cases = [validate_case(jan)]
    cases += [
        runtime(cal, "children", {"period": coords("quarter", 2024, 1), "level": "week"}, "LEVEL_NOT_NESTED"),
        runtime(cal, "children", {"period": coords("period", 2024, 1), "level": "week"}, "LEVEL_NOT_NESTED"),
        runtime(cal, "format", {"period": coords("week", 2024, 1)}, "TEMPLATE_MISSING"),
        runtime(cal, "format", {"period": coords("quarter", 2024, 1), "scheme": "be"}, "TEMPLATE_MISSING"),
        runtime(cal, "format", {"period": coords("year", 9500), "scheme": "be"}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": "0001-01-01"}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": "0001-06-01"}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": "0001-12-31"}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": "9999-01-01"}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": "9999-12-31"}, "OUT_OF_RANGE"),
        runtime(cal, "period", year_args(1), "OUT_OF_RANGE"),
        runtime(cal, "period", year_args(9999), "OUT_OF_RANGE"),
        runtime(cal, "period", year_args(12000), "OUT_OF_RANGE"),
        runtime(cal, "shift", {"period": coords("year", 9998), "n": 1}, "OUT_OF_RANGE"),
        runtime(cal, "shift", {"period": coords("quarter", 2, 1), "n": -1}, "OUT_OF_RANGE"),
    ]
    desc = (
        "Runtime errors on a 1 January fixed-date calendar. Fiscal year 1 starts 0001-01-01 and fiscal year 9999 ends 9999-12-31, "
        "so neither lies wholly in 0001-01-02..9999-12-30 and both are OUT_OF_RANGE. Formatting {yyyy} for a year number above 9999 "
        "after offset (9500 + 543) is OUT_OF_RANGE. Weeks do not nest in quarters or periods of a fixed-date year."
    )
    out.append(vector("runtime-fixed-jan-1", desc, src, jan, cases))

    cal = Calendar(nrf)
    first, last = 0, cal.last_key()
    s_first, _ = cal.key_bounds(first)
    _, e_last = cal.key_bounds(last)
    cases = [validate_case(nrf)]
    cases += [
        runtime(cal, "locate", {"date": iso(s_first - 1)}, "OUT_OF_RANGE"),
        runtime(cal, "locate", {"date": iso(e_last)}, "OUT_OF_RANGE"),
        runtime(cal, "period", year_args(cal.number(first) - 1), "OUT_OF_RANGE"),
        runtime(cal, "period", year_args(cal.number(last) + 1), "OUT_OF_RANGE"),
        runtime(cal, "shift", {"period": coords("week", cal.number(last), 1), "n": 60}, "OUT_OF_RANGE"),
        runtime(cal, "dimension", {"start": iso(s_first - 1), "end_exclusive": iso(s_first + 1)}, "OUT_OF_RANGE"),
        runtime(cal, "dimension", {"start": iso(e_last - 1), "end_exclusive": iso(e_last + 1)}, "OUT_OF_RANGE"),
        runtime(cal, "dimension", {"start": iso(e_last), "end_exclusive": iso(e_last + 1)}, "OUT_OF_RANGE"),
    ]
    assert [c["expect_error"]["path"] for c in cases[-3:]] == ["start", "end_exclusive", "start"]
    desc = (
        f"The days just outside the first ({cal.number(first)}) and last ({cal.number(last)}) NRF fiscal years that lie wholly in the supported range. "
        "dimension reports OUT_OF_RANGE at start when the fiscal year of start is out of range, otherwise at end_exclusive."
    )
    out.append(vector("runtime-out-of-range-nrf", desc, src, nrf, cases))
    return out


# 0.2.0: exceptions.history ---------------------------------------------------------------------------------

HISTORY_SPEC = "spec/definition-v1.md, exceptions (fiscalclock 0.2.0, ADR-0032), and spec/api-v1.md, Paths for common errors"
HISTORY_CHECKED = (
    "Manual reading of the 0.2.0 text of " + SPEC_BASE + "definition-v1.md#exceptions and " + SPEC_BASE + "api-v1.md#error "
    "(Paths for common errors), 2026-11-15"
)
CROSS_CHECKED = HISTORY_CHECKED + "; conformance/generators/fiscal_oracle.py Calendar.change_errors gives the same codes, paths and order (asserted)"
H0, H1 = "exceptions.history[0]", "exceptions.history[1]"
T0 = H0 + ".transition"
TS0 = T0 + ".subdivision"
WEEK_BASED_DECEMBER = {"type": "week_based", "anchor": {"edge": "end", "month": 12, "day": "last", "rule": "last"}}
PATTERN_4_4_5 = {"type": "week_pattern", "periods": [4, 4, 5] * 4, "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}}


def hset(path: str, value):
    """setp on history entry 0: hset("transition.start", ...) sets exceptions.history[0].transition.start."""
    return setp("exceptions.history.0." + path, value)


def hdel(path: str):
    return delp("exceptions.history.0." + path)


def jul_to_apr() -> dict:
    return hv.jul_to_apr_definition()


def week_pattern_transition() -> dict:
    return hv.nrf_to_december_definition()


def jan_to(frm: str) -> dict:
    """1 January years changing to 1 April years on frm, without a transition."""
    return hv.with_history(fixed_base(), hv.entry(frm, *hv.fixed_rule(4, 1)))


def jul_to_apr_then(second: dict) -> dict:
    d = jul_to_apr()
    d["exceptions"]["history"].append(second)
    return d


def named(year_number: str) -> dict:
    return naming({"fy": scheme(year_number, {"year": "FY{yyyy}"})})


# (name, definition, expected error(s), section anchor in definition-v1.md, paraphrase of the spec rule)
HISTORY_BLOCK = [
    ("exceptions-empty-object", edit(nrf, setp("exceptions", {})), {"code": "MISSING_FIELD", "path": "exceptions.history"}, "exceptions", "history is required inside exceptions"),
    ("exceptions-history-empty", edit(jul_to_apr(), setp("exceptions.history", [])), {"code": "INVALID_VALUE", "path": "exceptions.history"}, "exceptions", "An empty history array is INVALID_VALUE at exceptions.history"),
    ("exceptions-history-null", edit(jul_to_apr(), setp("exceptions.history", None)), {"code": "INVALID_TYPE", "path": "exceptions.history"}, "exceptions", "history is an array of history entries, so null is the wrong type"),
    ("exceptions-not-object", edit(nrf, setp("exceptions", [])), {"code": "INVALID_TYPE", "path": "exceptions"}, "top-level", "exceptions is an object or null"),
    ("exceptions-overrides", edit(jul_to_apr(), setp("exceptions.overrides", [])), {"code": "UNSUPPORTED_FEATURE", "path": "exceptions.overrides"}, "exceptions", "overrides is reserved: any value is UNSUPPORTED_FEATURE"),
    ("exceptions-overrides-null", edit(jul_to_apr(), setp("exceptions.overrides", None)), {"code": "UNSUPPORTED_FEATURE", "path": "exceptions.overrides"}, "exceptions", "overrides is reserved: any value, null included, is UNSUPPORTED_FEATURE"),
    ("exceptions-transitions-unknown", edit(jul_to_apr(), setp("exceptions.transitions", [])), {"code": "UNKNOWN_FIELD", "path": "exceptions.transitions"}, "exceptions", "exceptions has the fields history and overrides; transitions is an unknown field"),
    ("history-missing-from", edit(jul_to_apr(), hdel("from")), {"code": "MISSING_FIELD", "path": H0 + ".from"}, "history-entries", "from is required in a history entry"),
    ("history-missing-year", edit(jul_to_apr(), hdel("year")), {"code": "MISSING_FIELD", "path": H0 + ".year"}, "history-entries", "year is required in a history entry"),
    ("history-missing-subdivision", edit(jul_to_apr(), hdel("subdivision")), {"code": "MISSING_FIELD", "path": H0 + ".subdivision"}, "history-entries", "subdivision is required in a history entry"),
    ("history-unknown-field", edit(jul_to_apr(), hset("note", "x")), {"code": "UNKNOWN_FIELD", "path": H0 + ".note"}, "history-entries", "Each entry has exactly the fields from, year, subdivision and transition"),
    ("history-week-field", edit(jul_to_apr(), hset("week", {"starts_on": "monday", "numbering": "contains_start"})), {"code": "UNKNOWN_FIELD", "path": H0 + ".week"}, "history-entries", "week is global: a history entry has no week field (UNKNOWN_FIELD)"),
    ("history-naming-field", edit(jul_to_apr(), hset("naming", named("start"))), {"code": "UNKNOWN_FIELD", "path": H0 + ".naming"}, "history-entries", "naming is global: a history entry has no naming field (UNKNOWN_FIELD)"),
    ("history-from-not-string", edit(jul_to_apr(), hset("from", 20250401)), {"code": "INVALID_TYPE", "path": H0 + ".from"}, "history-entries", "A date in exceptions that is not a string is INVALID_TYPE"),
    ("history-from-not-a-date", edit(jul_to_apr(), hset("from", "2025-02-29")), {"code": "INVALID_VALUE", "path": H0 + ".from"}, "history-entries", "A string that is not a valid YYYY-MM-DD date is INVALID_VALUE; INVALID_DATE is only for operation arguments"),
    ("history-from-not-iso", edit(jul_to_apr(), hset("from", "2025-4-1")), {"code": "INVALID_VALUE", "path": H0 + ".from"}, "history-entries", "A date must be written YYYY-MM-DD; any other string is INVALID_VALUE"),
    ("history-from-before-range", edit(jul_to_apr(), both(hset("from", "0001-12-31"), hset("transition", None))), {"code": "INVALID_VALUE", "path": H0 + ".from"}, "history-entries", "A date before 0002-01-01 is INVALID_VALUE"),
    ("history-from-after-range", edit(jul_to_apr(), hset("from", "9999-01-01")), {"code": "INVALID_VALUE", "path": H0 + ".from"}, "history-entries", "A date after 9998-12-31 is INVALID_VALUE"),
    ("history-subdivision-stub", edit(jul_to_apr(), hset("subdivision.stub", {})), {"code": "UNSUPPORTED_FEATURE", "path": H0 + ".subdivision.stub"}, "reserved-for-later-releases", "A reserved field inside a history entry is rejected at the prefixed path, for example exceptions.history[0].subdivision.stub"),
    ("history-subdivision-year-mismatch", edit(jul_to_apr(), hset("subdivision.month_start_day", 2)), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": H0 + ".subdivision.month_start_day"}, "history-entries", "An entry's month_start_day must equal the entry's own year.start.day"),
    ("history-short-month-policy-missing", edit(jul_to_apr(), both(hset("year.start.day", 30), hset("subdivision.month_start_day", 30))), {"code": "SHORT_MONTH_POLICY_MISSING", "path": H0 + ".year.short_month"}, "history-entries", "An entry's fixed_date year with start.day 29-31 needs short_month"),
    ("history-extra-week-missing", edit(week_pattern_transition(), hdel("subdivision.extra_week")), {"code": "EXTRA_WEEK_MISSING", "path": H0 + ".subdivision.extra_week"}, "history-entries", "An entry's week_pattern needs extra_week, as at the top level; missing is EXTRA_WEEK_MISSING at the prefixed path"),
    ("history-extra-week-out-of-range", edit(week_pattern_transition(), hset("subdivision.extra_week.period", 13)), {"code": "EXTRA_WEEK_OUT_OF_RANGE", "path": H0 + ".subdivision.extra_week.period"}, "history-entries", "An entry's extra_week.period outside 1 to the length of its periods (12) is EXTRA_WEEK_OUT_OF_RANGE at the prefixed path"),
    ("history-weeks-sum-mismatch", edit(week_pattern_transition(), hset("subdivision.periods", [4, 4, 5] * 3 + [4, 4, 4])), {"code": "WEEKS_SUM_MISMATCH", "path": H0 + ".subdivision.periods"}, "history-entries", "An entry's week_pattern periods must sum to 52"),
    ("transition-start-equals-from", edit(jul_to_apr(), hset("transition.start", "2025-04-01")), {"code": "INVALID_VALUE", "path": T0 + ".start"}, "transitions", "transition.start on or after from is INVALID_VALUE at transition.start, a block-level check"),
    ("transition-start-after-from", edit(jul_to_apr(), hset("transition.start", "2025-07-01")), {"code": "INVALID_VALUE", "path": T0 + ".start"}, "transitions", "transition.start on or after from is INVALID_VALUE at transition.start, a block-level check"),
    ("transition-start-before-range", edit(jul_to_apr(), hset("transition.start", "0001-07-01")), {"code": "INVALID_VALUE", "path": T0 + ".start"}, "history-entries", "A date before 0002-01-01 is INVALID_VALUE"),
    ("transition-start-not-string", edit(jul_to_apr(), hset("transition.start", None)), {"code": "INVALID_TYPE", "path": T0 + ".start"}, "history-entries", "A date in exceptions that is not a string is INVALID_TYPE"),
    ("transition-missing-start", edit(jul_to_apr(), hdel("transition.start")), {"code": "MISSING_FIELD", "path": T0 + ".start"}, "transitions", "start is required in a transition"),
    ("transition-missing-subdivision", edit(jul_to_apr(), hdel("transition.subdivision")), {"code": "MISSING_FIELD", "path": TS0}, "transitions", "subdivision is required in a transition"),
    ("transition-unknown-field", edit(jul_to_apr(), hset("transition.year", {"type": "fixed_date", "start": {"month": 7, "day": 1}})), {"code": "UNKNOWN_FIELD", "path": T0 + ".year"}, "transitions", "A transition has the fields start and subdivision; it has no year block"),
    ("transition-week-pattern-extra-week", edit(week_pattern_transition(), hset("transition.subdivision.extra_week", {"period": 11})), {"code": "UNKNOWN_FIELD", "path": TS0 + ".extra_week"}, "transitions", "A transition week_pattern has no extra_week; the field is UNKNOWN_FIELD there"),
    ("transition-week-pattern-periods-empty", edit(week_pattern_transition(), hset("transition.subdivision.periods", [])), {"code": "INVALID_VALUE", "path": TS0 + ".periods"}, "transitions", "An empty transition periods array is INVALID_VALUE (block-level); quarters are then not compared with it"),
    ("transition-week-pattern-quarters-sum", edit(week_pattern_transition(), hset("transition.subdivision.quarters", [3, 3, 3, 3])), {"code": "QUARTERS_SUM_MISMATCH", "path": TS0 + ".quarters"}, "transitions", "A transition week_pattern's quarters must sum to the length of its periods (block-level)"),
    ("transition-month-start-day-29", edit(jul_to_apr(), hset("transition.subdivision.month_start_day", 29)), {"code": "INVALID_VALUE", "path": TS0 + ".month_start_day"}, "transitions", "A transition's month_start_day is 1-28; outside is INVALID_VALUE"),
    ("transition-start-equals-from-and-month-start-day-29", edit(jul_to_apr(), both(hset("transition.start", "2025-04-01"), hset("transition.subdivision.month_start_day", 29))), [{"code": "INVALID_VALUE", "path": T0 + ".start"}, {"code": "INVALID_VALUE", "path": TS0 + ".month_start_day"}], "transitions", "transition.start on or after from and a month_start_day outside 1-28 are both block-level, and block-level errors are reported together, sorted by path"),
    ("transition-subdivision-stub", edit(jul_to_apr(), hset("transition.subdivision.stub", {})), {"code": "UNSUPPORTED_FEATURE", "path": TS0 + ".stub"}, "transitions", "The field stub is reserved in a transition subdivision, as at the top level"),
    ("transition-type-table", edit(jul_to_apr(), hset("transition.subdivision.type", "table")), {"code": "INVALID_VALUE", "path": TS0 + ".type"}, "transitions", "Any other unknown transition subdivision type, including table, is INVALID_VALUE"),
    ("invalid-template-yy-end-alone", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yy_end}")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "templates", "Every template must contain {yyyy} or {yy}; {yy_end} alone is not enough"),
    ("invalid-template-yy-next-and-yy-end", edit(fixed, setp("naming.schemes.fy.templates.year", "FY{yy_next}-{yy_end}")), {"code": "INVALID_TEMPLATE", "path": "naming.schemes.fy.templates.year"}, "templates", "{yy_next} and {yy_end} together are not enough without {yyyy} or {yy}"),
]

# Cross-block checks: (name, definition, expected error(s), paraphrase). fiscal_oracle.py computes each (asserted).
HISTORY_CROSS = [
    ("change-not-on-boundary-transition-start", edit(jul_to_apr(), both(hset("transition.start", "2024-08-01"), hset("transition.subdivision.quarters", [3, 3, 2]))),
     {"code": "CHANGE_NOT_ON_BOUNDARY", "path": T0 + ".start"},
     "The change point, transition.start 2024-08-01, is not the first day of a 1 July year under the previous (top-level) rule"),
    ("change-not-on-boundary-from-own-rule", edit(jul_to_apr(), both(hset("from", "2025-05-01"), hset("transition.subdivision.quarters", [3, 3, 4]))),
     {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"},
     "from 2025-05-01 is not the first day of a 1 April year under the entry's own rule"),
    ("change-not-on-boundary-from-previous-rule", jan_to("2025-04-01"),
     {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"},
     "Without a transition the change point is from, and 2025-04-01 is not the first day of a 1 January year under the previous (top-level) rule"),
    ("change-not-on-boundary-from-both-rules", jan_to("2025-05-01"),
     [{"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"}, {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"}],
     "from 2025-05-01, with no transition, is a year start under neither the previous rule (1 January) nor the entry's own rule (1 April), so both errors are reported at from, the previous regime's first"),
    ("exceptions-overlap-from", jul_to_apr_then(hv.entry("2025-04-01", *hv.fixed_rule(4, 1, (4, 4, 4)))),
     {"code": "EXCEPTIONS_OVERLAP", "path": H1 + ".from"},
     "Entry 1's change point, its from 2025-04-01, is on entry 0's from, so entry 0's regime would have no fiscal year"),
    ("exceptions-overlap-transition-start", jul_to_apr_then(hv.entry("2026-04-01", *hv.fixed_rule(4, 1, (4, 4, 4)), start="2025-04-01", transition_sub=hv.months(1, [3, 3, 3, 3]))),
     {"code": "EXCEPTIONS_OVERLAP", "path": H1 + ".transition.start"},
     "Entry 1's change point, its transition.start 2025-04-01, is on entry 0's from"),
    ("exceptions-overlap-and-not-on-boundary", jul_to_apr_then(hv.entry("2024-10-01", *hv.fixed_rule(10, 1))),
     [{"code": "CHANGE_NOT_ON_BOUNDARY", "path": H1 + ".from"}, {"code": "EXCEPTIONS_OVERLAP", "path": H1 + ".from"}],
     "Entry 1's from 2024-10-01 is before entry 0's from and is not the first day of a 1 April year under entry 0's rule; the checks run independently and the errors are sorted by path, then code"),
    ("transition-month-start-day-mismatch", edit(jul_to_apr(), hset("transition.subdivision.month_start_day", 15)),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".month_start_day"},
     "A calendar_months transition's month_start_day (15) differs from the day of transition.start and of from (1)"),
    ("transition-month-start-day-mismatch-skips-quarters", edit(jul_to_apr(), both(hset("transition.subdivision.month_start_day", 15), hset("transition.subdivision.quarters", [3, 3]))),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".month_start_day"},
     "When a calendar_months transition's month_start_day check fails, its quarters are not compared with its number of months, so quarters summing to 6 are not also reported"),
    ("transition-month-start-day-matches-start-only",
     hv.with_history(fixed_date(1, 15, "monday", named("start")), hv.entry("2025-04-01", *hv.fixed_rule(4, 1), start="2024-01-15", transition_sub=hv.months(15, [3] * 5))),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".month_start_day"},
     "15 January years change to 1 April years through a transition from 2024-01-15 to 2025-04-01. The transition's month_start_day 15 is the day of transition.start but not of from (1), which is enough for the error; its quarters are then not compared with its number of months"),
    ("transition-month-start-day-matches-from-only",
     hv.with_history(fixed_date(1, 15, "monday", named("start")), hv.entry("2025-04-01", *hv.fixed_rule(4, 1), start="2024-01-15", transition_sub=hv.months(1, [3] * 5))),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".month_start_day"},
     "As above, but the transition's month_start_day 1 is the day of from and not of transition.start (15)"),
    ("transition-quarters-sum-mismatch", edit(jul_to_apr(), hset("transition.subdivision.quarters", [3, 3])),
     {"code": "QUARTERS_SUM_MISMATCH", "path": TS0 + ".quarters"},
     "The transition from 2024-07-01 to 2025-04-01 has (12 x 2025 + 4) - (12 x 2024 + 7) = 9 months, but its quarters sum to 6"),
    ("transition-week-pattern-wrong-weekday-and-length",
     hv.with_history(fixed_date(7, 1, "sunday", named("majority")), hv.entry("2024-12-29", WEEK_BASED_DECEMBER, PATTERN_4_4_5, start="2024-07-01", transition_sub=hv.weeks([26], [1]))),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".type"},
     "A week_pattern transition from Monday 2024-07-01 (weeks start on Sunday) to 2024-12-29 is 181 days: it fails both the week-start and the whole-weeks condition, which is one error, and its periods are not compared with a length that is not whole weeks"),
    ("transition-week-pattern-wrong-weekday",
     hv.with_history(fixed_date(7, 1, "sunday", named("start")), hv.entry("2025-03-24", *hv.fixed_rule(3, 24), start="2024-07-01", transition_sub=hv.weeks([37], [1]))),
     [{"code": "WEEKS_SUM_MISMATCH", "path": TS0 + ".periods"}, {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".type"}],
     "A week_pattern transition from Monday 2024-07-01 (weeks start on Sunday) to 2025-03-24 lasts 266 days, 38 whole weeks, but does not start on a week start. Because the length is whole weeks, periods are still compared with it, and they sum to 37. Sorted by path, periods comes before type"),
    ("transition-week-pattern-not-whole-weeks",
     hv.with_history(week_based("end", 9, "last", "last", "sunday", [4, 4, 5] * 4, [3, 3, 3, 3], 1, named("start")),
                     hv.entry("2024-01-01", *hv.fixed_rule(1, 1), start="2023-10-01", transition_sub=hv.weeks([13], [1]))),
     {"code": "SUBDIVISION_YEAR_MISMATCH", "path": TS0 + ".type"},
     "A week_pattern transition from Sunday 2023-10-01, a week start, to 2024-01-01 lasts 92 days, not a whole number of weeks"),
    ("transition-weeks-sum-mismatch", hv.nrf_to_december_definition(periods=(4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 3)),
     {"code": "WEEKS_SUM_MISMATCH", "path": TS0 + ".periods"},
     "The week_pattern transition from 2024-02-04 to 2024-12-29 is 47 weeks, but its periods sum to 46"),
]

# Year numbering across a change: (name, definition, code, details.years, explanation). Computed by the oracle's scan (asserted).
HISTORY_NAMING = [
    ("year-number-collision-across-change",
     hv.with_history(fixed_date(1, 1, "monday", named("start")), hv.entry("2024-07-01", *hv.fixed_rule(7, 1), start="2024-01-01", transition_sub=hv.months(1, [3, 3]))),
     "YEAR_NUMBER_COLLISION", [2024],
     "Calendar years change to 1 July years through a six-month transition, 2024-01-01 to 2024-06-30. Numbered by 'start', the transition and the year from 1 July 2024 both get 2024, so the number does not increase across the change. "
     "That pair is across a change, so details.years names the later year's number, 2024; no other pair breaks the rules"),
    ("majority-tie-transition",
     hv.with_history(fixed_date(12, 1, "monday", named("majority")), hv.entry("2025-02-01", *hv.fixed_rule(2, 1), start="2024-12-01", transition_sub=hv.months(1, [2]))),
     "MAJORITY_TIE", [2024],
     "1 December years change to 1 February years through a two-month transition, 2024-12-01 to 2025-01-31, with 31 days in 2024 and 31 in 2025, so no calendar year holds more than half. "
     "Every 1 December year and every 1 February year has a majority, so details.years lists only the calendar year in which the transition starts, 2024"),
    ("majority-tie-three-calendar-years",
     hv.with_history(fixed_date(7, 1, "monday", named("majority")), hv.entry("2026-07-01", *hv.fixed_rule(7, 1, (4, 4, 4)), start="2024-07-01", transition_sub=hv.months(1, [3] * 8))),
     "MAJORITY_TIE", [2024],
     "A 24-month transition, 2024-07-01 to 2026-06-30, has 184 days in 2024, 365 in 2025 and 181 in 2026; 365 of 730 is exactly half, so no calendar year holds more than half. "
     "Every 1 July year has 184 days in its first calendar year, so details.years lists only the calendar year in which the transition starts, 2024"),
]


def as_list(expected) -> list[dict]:
    """The list form of expect_error, which the runners compare with the whole sorted error list (a single object is compared with the first error only)."""
    return expected if isinstance(expected, list) else [expected]


def history_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in HISTORY_BLOCK:
        url = DEFINITION_URL if anchor == "top-level" else f"{DEFINITION_URL}#{anchor}"
        desc = (
            f"Invalid definition (fiscalclock 0.2.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", HISTORY_SPEC, HISTORY_CHECKED, url), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    for name, defn, expected, rule in HISTORY_CROSS:
        got = [e.expect_error() for e in Calendar(defn).change_errors()]
        assert got == as_list(expected), (name, got)
        desc = (
            "Invalid definition (fiscalclock 0.2.0), rejected by the cross-block checks on exceptions.history, which run only when the "
            f"definition has no block-level error. {rule}. The complete error list is asserted (code and path of each error, sorted by path, then code)."
        )
        src = source("errors", HISTORY_SPEC, CROSS_CHECKED, DEFINITION_URL + "#cross-block-checks")
        out.append(vector(f"definition-{name}", desc, src, defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    for name, defn, code, years, why in HISTORY_NAMING:
        cal = Calendar(defn)
        assert not cal.change_errors(), name
        got = [e.expect_error() for e in cal.naming_errors()]
        assert got == [{"code": code, "path": "naming.schemes.fy.year_number", "details": {"years": years}}], (name, got)
        c = {"op": "validate", "args": {}, "expect_error": got}
        desc = (
            f"Invalid definition (fiscalclock 0.2.0). {why}. The complete error list is asserted (code, path and details)."
        )
        src = source(
            "errors",
            "spec/definition-v1.md, Year numbers must be unique (fiscalclock 0.2.0); path from spec/api-v1.md, Paths for common errors",
            HISTORY_CHECKED + "; fiscal_oracle.py Calendar.naming_errors scans every fiscal year in the supported range (asserted)",
            YEAR_NUMBERS_URL,
        )
        out.append(vector(f"definition-{name}", desc, src, defn, [c]))
    return out


# Table years and the table subdivision (fiscalclock 0.3.0, ADR-0022) -------------------------------------------

TABLE_SPEC = "spec/definition-v1.md, year and subdivision type table and Cross-block checks (fiscalclock 0.3.0, ADR-0022), and spec/api-v1.md error catalogue"
TABLE_CHECKED = (
    "Manual reading of the 0.3.0 text of " + SPEC_BASE + "definition-v1.md (year type table, subdivision type table, Timeline, "
    "Cross-block checks) and " + SPEC_BASE + "api-v1.md#error-catalogue, 2026-11-26"
)
TABLE_CROSS_CHECKED = TABLE_CHECKED + "; conformance/generators/fiscal_oracle.py Calendar.change_errors gives the same codes, paths and order (asserted)"
CHANGED_85 = "This vector replaces a 0.2.0 vector whose expected error changed in 0.3.0, as issue #85 explains"
NEPAL = tv.nepal_definition()
ERP = tv.erp_definition()
ERP_N = len(ERP["subdivision"]["boundaries"]) - 1


def erp_boundaries(fn) -> list[str]:
    b = list(ERP["subdivision"]["boundaries"])
    fn(b)
    return b


# (name, definition, expected error(s), section anchor in definition-v1.md, paraphrase of the spec rule)
TABLE_BLOCK = [
    ("table-year-too-few-boundaries", edit(NEPAL, setp("year.boundaries", ["2024-07-16"])), {"code": "INVALID_VALUE", "path": "year.boundaries"}, "type-table", "A table year's boundaries has at least 2 entries; fewer is INVALID_VALUE at year.boundaries"),
    ("table-year-boundary-not-string", edit(NEPAL, setp("year.boundaries.1", 20250717)), {"code": "INVALID_TYPE", "path": "year.boundaries[1]"}, "type-table", "An entry that is not a string is INVALID_TYPE at year.boundaries[k]"),
    ("table-year-boundary-not-a-date", edit(NEPAL, setp("year.boundaries.1", "2025-02-30")), {"code": "INVALID_VALUE", "path": "year.boundaries[1]"}, "type-table", "An entry that is not a YYYY-MM-DD date is INVALID_VALUE at year.boundaries[k]"),
    ("table-year-boundary-before-range", edit(NEPAL, setp("year.boundaries.0", "0001-01-01")), {"code": "INVALID_VALUE", "path": "year.boundaries[0]"}, "type-table", "An entry before 0001-01-02 is INVALID_VALUE at year.boundaries[k]"),
    ("table-year-not-increasing", edit(NEPAL, setp("year.boundaries", ["2024-07-16", "2026-07-17", "2025-07-17", "2025-07-17"])),
     [{"code": "TABLE_NOT_INCREASING", "path": "year.boundaries[2]"}, {"code": "TABLE_NOT_INCREASING", "path": "year.boundaries[3]"}], "type-table",
     "An entry on or before its predecessor is TABLE_NOT_INCREASING at year.boundaries[k], once for every such k: entry 2 is before entry 1 and entry 3 equals entry 2"),
    ("table-year-calendar-months", edit(NEPAL, setp("subdivision", {"type": "calendar_months", "month_start_day": 16, "quarters": [3, 3, 3, 3]})), {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.type"}, "type-table", "A table year needs a table subdivision; calendar_months is UNSUPPORTED_COMBINATION at subdivision.type"),
    ("table-year-week-pattern", edit(NEPAL, setp("subdivision", copy.deepcopy(PATTERN_4_4_5))), {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.type"}, "type-table", "A table year needs a table subdivision; week_pattern is UNSUPPORTED_COMBINATION at subdivision.type"),
    ("table-subdivision-too-few-boundaries", edit(ERP, setp("subdivision.boundaries", ["2023-01-01"])), {"code": "INVALID_VALUE", "path": "subdivision.boundaries"}, "type-table-1", "A table subdivision's boundaries has at least 2 entries; fewer is INVALID_VALUE at subdivision.boundaries"),
    ("table-subdivision-boundary-not-string", edit(ERP, setp("subdivision.boundaries.3", None)), {"code": "INVALID_TYPE", "path": "subdivision.boundaries[3]"}, "type-table-1", "The entry rules of a table year's boundaries apply at subdivision.boundaries[k]: not a string is INVALID_TYPE"),
    ("table-subdivision-boundary-not-a-date", edit(ERP, setp("subdivision.boundaries.3", "2023-13-01")), {"code": "INVALID_VALUE", "path": "subdivision.boundaries[3]"}, "type-table-1", "The entry rules of a table year's boundaries apply at subdivision.boundaries[k]: not a date is INVALID_VALUE"),
    ("table-subdivision-not-increasing", edit(ERP, setp("subdivision.boundaries.2", ERP["subdivision"]["boundaries"][1])), {"code": "TABLE_NOT_INCREASING", "path": "subdivision.boundaries[2]"}, "type-table-1", "TABLE_NOT_INCREASING applies to a table subdivision's boundaries too: entry 2 equals entry 1"),
    ("year-number-table", edit(nrf, setp("naming.schemes.nrf.year_number", "table")), {"code": "INVALID_VALUE", "path": "naming.schemes.nrf.year_number"}, "naming",
     "year_number is start, end or majority; any other value, table included, is INVALID_VALUE (UNSUPPORTED_FEATURE in 0.2.0). " + CHANGED_85 + ", definition-unsupported-feature-year-number-table"),
    ("history-year-table-calendar-months", edit(jul_to_apr(), both(hset("year", {"type": "table", "boundaries": ["2025-04-01", "2026-04-01"]}), hset("subdivision", hv.months(1, [3, 3, 3, 3])))),
     {"code": "UNSUPPORTED_COMBINATION", "path": H0 + ".subdivision.type"}, "history-entries",
     "An entry's year is validated as the top-level year: year type table is no longer reserved, and a table year with a calendar_months subdivision is UNSUPPORTED_COMBINATION at the prefixed path. " + CHANGED_85 + ", definition-history-year-reserved, which expected UNSUPPORTED_FEATURE for year type table"),
    ("history-table-subdivision-not-increasing", edit(tv.rule_then_table_definition(), hset("subdivision.boundaries.1", "2023-12-31")), {"code": "TABLE_NOT_INCREASING", "path": H0 + ".subdivision.boundaries[1]"}, "history-entries", "An entry's table subdivision is validated as the top-level one, at the prefixed path: entry 1 is before entry 0"),
]

# Cross-block checks with tables: (name, definition, expected error(s), paraphrase). fiscal_oracle.py computes each (asserted).
TABLE_CROSS = [
    ("table-subdivision-first-not-year-start", edit(ERP, setp("subdivision.boundaries.0", "2023-01-02")), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": "subdivision.boundaries[0]"},
     "The first entry, 2023-01-02, is not the first day of a 1 January fiscal year"),
    ("table-subdivision-last-not-year-start", edit(ERP, setp(f"subdivision.boundaries.{ERP_N}", "2026-01-02")), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": f"subdivision.boundaries[{ERP_N}]"},
     "The last entry, 2026-01-02, is not the first day of a 1 January fiscal year"),
    ("table-subdivision-first-and-last-not-year-start", edit(ERP, both(setp("subdivision.boundaries.0", "2023-01-02"), setp(f"subdivision.boundaries.{ERP_N}", "2026-01-02"))),
     [{"code": "SUBDIVISION_YEAR_MISMATCH", "path": "subdivision.boundaries[0]"}, {"code": "SUBDIVISION_YEAR_MISMATCH", "path": f"subdivision.boundaries[{ERP_N}]"}],
     "Both the first and the last entry fail; both errors are reported, and the listing and quarters rows do not run"),
    ("table-subdivision-year-start-not-listed", edit(ERP, setp("subdivision.boundaries", erp_boundaries(lambda b: b.remove("2024-01-01")))), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": "subdivision.boundaries"},
     "2024-01-01, the first day of a fiscal year between the first and last entry, is not listed; the quarters row then does not run"),
    ("table-subdivision-quarters-sum-mismatch", edit(ERP, setp("subdivision.boundaries", erp_boundaries(lambda b: b.remove("2024-02-26")))), {"code": "QUARTERS_SUM_MISMATCH", "path": "subdivision.quarters"},
     "With 2024-02-26 removed, fiscal year 2024 holds 12 listed periods, but quarters sum to 13"),
    ("table-year-subdivision-last-not-year-end", edit(NEPAL, setp("subdivision.boundaries.36", "2027-07-18")), {"code": "SUBDIVISION_YEAR_MISMATCH", "path": "subdivision.boundaries[36]"},
     "In a table year, the subdivision's last entry may be a listed year start or the day after the last listed year (2027-07-17); 2027-07-18 is neither"),
    ("history-table-subdivision-quarters-sum-mismatch", edit(tv.rule_then_table_definition(), hset("subdivision.boundaries", erp_boundaries(lambda b: b.remove("2024-02-26"))[13:])),
     {"code": "QUARTERS_SUM_MISMATCH", "path": H0 + ".subdivision.quarters"},
     "An entry's table subdivision is checked against the entry's own year block, at the prefixed path: with 2024-02-26 removed, 2024 holds 12 listed periods, but quarters sum to 13"),
    ("history-table-change-after-table-end", hv.with_history(ERP, hv.entry("2027-01-01", *hv.fixed_rule(1, 1))), {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"},
     "Regime 0's table covers 2023 to 2025, so its change point may be a listed year start or 2026-01-01, the day after its last year; from 2027-01-01 is neither"),
    ("history-table-from-before-own-table", edit(tv.rule_then_table_definition(), hset("from", "2023-01-01")), {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"},
     "The entry's own rule has a table that starts on 2024-01-01, so from 2023-01-01 is not the first day of a fiscal year the table covers, although it is a 1 January"),
    ("history-table-from-at-own-table-end", edit(tv.rule_then_table_definition(), hset("from", "2026-01-01")), {"code": "CHANGE_NOT_ON_BOUNDARY", "path": H0 + ".from"},
     "from 2026-01-01 is the day after the entry's own table's last year; that day counts only for c(i) under the previous regime's rule, not for from under the entry's own rule"),
]


def one_period_tables(boundaries: list[str], year_number: str) -> dict:
    return {"spec_version": 1, "year": tv.table_year(boundaries), "week": {"starts_on": "monday", "numbering": "contains_start"},
            "subdivision": tv.table(boundaries, [1]), "naming": named(year_number)}


# Year numbering over the years a table covers: (name, definition, code, details.years, explanation). Computed by the oracle's scan (asserted).
TABLE_NAMING = [
    ("table-year-number-collision", one_period_tables(["2024-01-01", "2024-12-31", "2026-01-01"], "start"), "YEAR_NUMBER_COLLISION", [2024],
     "Illustrative table years 2024-01-01 to 2024-12-30 and 2024-12-31 to 2025-12-31, each one period. Numbered by 'start', both get 2024"),
    ("table-majority-tie", one_period_tables(["2024-12-31", "2025-01-02", "2026-01-02"], "majority"), "MAJORITY_TIE", [2024],
     "Illustrative table years 2024-12-31 to 2025-01-01 (one day in each calendar year, so no majority) and 2025-01-02 to 2026-01-01"),
]


STUB_SPEC = "spec/definition-v1.md, subdivision type week_pattern and stub (fiscalclock 0.3.0, ADR-0024), and spec/api-v1.md error catalogue"
STUB_CHECKED = (
    "Manual reading of the 0.3.0 text of " + SPEC_BASE + "definition-v1.md (subdivision type week_pattern, stub, Cross-block checks) and "
    + SPEC_BASE + "api-v1.md#error-catalogue, 2026-12-04"
)
CHANGED_86 = "This vector replaces a 0.2.0 vector whose expected error changed in 0.3.0, as issue #86 explains"
STUB = {"anchor": {"month": 4, "day": 1, "rule": "nearest"}, "absorb": "first_and_last"}
QUARTER_STUB = {"type": "week_pattern", "periods": [13, 13, 13, 13], "quarters": [1, 1, 1, 1], "stub": STUB}
quarter_stub = edit(fixed, both(setp("week.starts_on", "sunday"), setp("subdivision", QUARTER_STUB)))

# (name, definition, expected error(s), section anchor in definition-v1.md, paraphrase of the spec rule)
STUB_BLOCK = [
    ("missing-field-stub", edit(fixed, setp("subdivision", week_pattern_in_fixed)), {"code": "MISSING_FIELD", "path": "subdivision.stub"}, "stub",
     "A week_pattern subdivision inside a fixed_date year without stub is MISSING_FIELD at subdivision.stub. " + CHANGED_86 + ", definition-unsupported-combination-week-pattern, which expected UNSUPPORTED_COMBINATION at subdivision.type"),
    ("history-missing-field-stub", edit(jul_to_apr(), hset("subdivision", copy.deepcopy(week_pattern_in_fixed))), {"code": "MISSING_FIELD", "path": H0 + ".subdivision.stub"}, "stub",
     "An entry's subdivision is validated as the top-level one: week_pattern inside its fixed_date year without stub is MISSING_FIELD at the prefixed path. " + CHANGED_86 + ", definition-history-unsupported-combination, which expected UNSUPPORTED_COMBINATION"),
    ("stub-without-fixed-year", edit(nrf, setp("subdivision.stub", STUB)), {"code": "STUB_WITHOUT_FIXED_YEAR", "path": "subdivision.stub"}, "stub",
     "stub inside a week_based year is STUB_WITHOUT_FIXED_YEAR"),
    ("stub-extra-week", edit(quarter_stub, setp("subdivision.extra_week", {"period": 4})), {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.extra_week"}, "stub",
     "extra_week is not allowed in a stub year, which has no 53rd week: UNSUPPORTED_COMBINATION at subdivision.extra_week"),
    ("stub-absorb-missing", edit(quarter_stub, delp("subdivision.stub.absorb")), {"code": "MISSING_FIELD", "path": "subdivision.stub.absorb"}, "stub",
     "stub.absorb is required"),
    ("stub-absorb-invalid", edit(quarter_stub, setp("subdivision.stub.absorb", "first")), {"code": "INVALID_VALUE", "path": "subdivision.stub.absorb"}, "stub",
     "first_and_last is the only value of stub.absorb in spec version 1; any other is INVALID_VALUE"),
    ("stub-anchor-edge", edit(quarter_stub, setp("subdivision.stub.anchor.edge", "end")), {"code": "UNKNOWN_FIELD", "path": "subdivision.stub.anchor.edge"}, "stub",
     "stub.anchor has month, day and rule but no edge, so edge is UNKNOWN_FIELD"),
    ("stub-anchor-day-29", edit(quarter_stub, setp("subdivision.stub.anchor.day", 29)), {"code": "INVALID_VALUE", "path": "subdivision.stub.anchor.day"}, "stub",
     "stub.anchor.day follows a week_based anchor's day: above 28 is INVALID_VALUE, with a hint to use last"),
    ("stub-in-calendar-months", edit(fixed, setp("subdivision.stub", STUB)), {"code": "UNSUPPORTED_FEATURE", "path": "subdivision.stub"}, "reserved-for-later-releases",
     "stub stays reserved in a calendar_months or table subdivision and in a transition: UNSUPPORTED_FEATURE"),
    ("weeks-sum-mismatch-stub", edit(quarter_stub, setp("subdivision.periods", [13, 13, 13, 14])), {"code": "WEEKS_SUM_MISMATCH", "path": "subdivision.periods"}, "stub",
     "periods must sum to 52 inside a fixed_date year too, otherwise WEEKS_SUM_MISMATCH"),
]

STUB_CROSS = [
    ("stub-out-of-bounds", edit(quarter_stub, setp("subdivision.stub.anchor", {"month": 6, "day": 1, "rule": "nearest"})), {"code": "STUB_OUT_OF_BOUNDS", "path": "subdivision.stub"},
     "With the anchor near 1 June, period 1 of every year has about 152 days against a nominal 13 weeks, so the seven-day bound fails: STUB_OUT_OF_BOUNDS at subdivision.stub"),
    ("history-stub-out-of-bounds", edit(jul_to_apr(), both(hset("year", {"type": "fixed_date", "start": {"month": 4, "day": 1}}), hset("subdivision", {**QUARTER_STUB, "stub": {"anchor": {"month": 4, "day": 1, "rule": "nearest"}, "absorb": "first_and_last"}}))),
     {"code": "STUB_OUT_OF_BOUNDS", "path": H0 + ".subdivision.stub"},
     "In a year from 1 April, an anchor near 1 April puts period 1 at 0 or about 7 days, or a whole year, against a nominal 13 weeks: STUB_OUT_OF_BOUNDS at the prefixed path"),
]


ANCHORED_SPEC = "spec/definition-v1.md, subdivision type anchored (fiscalclock 0.3.0, ADR-0033), and spec/api-v1.md error catalogue"
ANCHORED_CHECKED = (
    "Manual reading of the 0.3.0 text of " + SPEC_BASE + "definition-v1.md (subdivision type anchored, Transitions) and "
    + SPEC_BASE + "api-v1.md#error-catalogue, 2026-12-06"
)
CHANGED_87 = "This vector replaces a 0.2.0 vector whose expected error changed in 0.3.0, as issue #87 and ADR-0033 explain"
broadcast = anchored_vectors.broadcast_definition()

# (name, definition, expected error(s), section anchor in definition-v1.md, paraphrase of the spec rule)
ANCHORED_BLOCK = [
    ("anchored-in-fixed-date", edit(fixed, setp("subdivision", anchored_vectors.broadcast_subdivision())), {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.type"}, "type-anchored",
     "An anchored subdivision is valid only inside a week_based year; inside a fixed_date year it is UNSUPPORTED_COMBINATION"),
    ("transition-unsupported-combination-anchored", edit(jul_to_apr(), hset("transition.subdivision.type", "anchored")), {"code": "UNSUPPORTED_COMBINATION", "path": TS0 + ".type"}, "transitions",
     "A transition cannot use an anchored subdivision: UNSUPPORTED_COMBINATION at its type. " + CHANGED_87 + ", definition-transition-type-anchored, which expected UNSUPPORTED_FEATURE"),
    ("anchored-months-length", edit(broadcast, both(setp("subdivision.months", [3, 6, 9]), setp("subdivision.quarters", [1, 1, 1]))), {"code": "INVALID_VALUE", "path": "subdivision.months"}, "type-anchored",
     "months must have 4 or 12 entries; any other length is INVALID_VALUE"),
    ("anchored-month-13", edit(broadcast, setp("subdivision.months", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13])), {"code": "INVALID_VALUE", "path": "subdivision.months[11]"}, "type-anchored",
     "Each entry of months is a month from 1 to 12"),
    ("anchored-quarters-sum-mismatch", edit(broadcast, setp("subdivision.quarters", [3, 3, 3, 2])), {"code": "QUARTERS_SUM_MISMATCH", "path": "subdivision.quarters"}, "type-anchored",
     "quarters must sum to the number of entries in months, otherwise QUARTERS_SUM_MISMATCH"),
    ("anchored-extra-week", edit(broadcast, setp("subdivision.extra_week", {"period": 12})), {"code": "UNKNOWN_FIELD", "path": "subdivision.extra_week"}, "type-anchored",
     "extra_week is not a field of an anchored subdivision: UNKNOWN_FIELD"),
    ("anchored-anchor-month", edit(broadcast, setp("subdivision.anchor.month", 12)), {"code": "UNKNOWN_FIELD", "path": "subdivision.anchor.month"}, "type-anchored",
     "anchor has day and rule only; month is UNKNOWN_FIELD, because months gives each period's month"),
    ("anchored-anchor-day-29", edit(broadcast, setp("subdivision.anchor.day", 29)), {"code": "INVALID_VALUE", "path": "subdivision.anchor.day"}, "type-anchored",
     "anchor.day is 1 to 28 or last, as in a week_based anchor"),
    ("anchored-anchor-missing", edit(broadcast, delp("subdivision.anchor")), {"code": "MISSING_FIELD", "path": "subdivision.anchor"}, "type-anchored",
     "anchor is required"),
]


SPECIAL_SPEC = "spec/definition-v1.md, subdivision special_periods (fiscalclock 0.3.0, ADR-0034), and spec/api-v1.md error catalogue"
SPECIAL_CHECKED = (
    "Manual reading of the 0.3.0 text of " + SPEC_BASE + "definition-v1.md (Special periods, Transitions) and "
    + SPEC_BASE + "api-v1.md#error-catalogue, 2026-12-06"
)
CHANGED_89 = "This vector replaces a 0.2.0 vector whose expected error changed in 0.3.0, as issue #89 and ADR-0034 explain"

# (name, definition, expected error(s), section anchor in definition-v1.md, paraphrase of the spec rule)
SPECIAL_BLOCK = [
    ("transition-unsupported-combination-special-periods", edit(jul_to_apr(), hset("transition.subdivision.special_periods", 1)), {"code": "UNSUPPORTED_COMBINATION", "path": TS0 + ".special_periods"}, "transitions",
     "special_periods is not allowed in a transition: UNSUPPORTED_COMBINATION. " + CHANGED_89 + ", definition-transition-subdivision-special-periods, which expected UNSUPPORTED_FEATURE"),
    ("special-periods-in-table", edit(tv.erp_definition(), setp("subdivision.special_periods", 1)), None, "special-periods",
     "special_periods is not allowed in a table subdivision: UNSUPPORTED_COMBINATION"),
    ("special-periods-zero", edit(fixed, setp("subdivision.special_periods", 0)), {"code": "INVALID_VALUE", "path": "subdivision.special_periods"}, "special-periods",
     "special_periods is an integer from 1 to 4; 0 is INVALID_VALUE (omit the field for none)"),
    ("special-periods-five", edit(nrf, setp("subdivision.special_periods", 5)), {"code": "INVALID_VALUE", "path": "subdivision.special_periods"}, "special-periods",
     "special_periods is an integer from 1 to 4; 5 is INVALID_VALUE"),
    ("special-periods-not-integer", edit(fixed, setp("subdivision.special_periods", [])), {"code": "INVALID_TYPE", "path": "subdivision.special_periods"}, "special-periods",
     "special_periods is an integer; an array is INVALID_TYPE"),
]


def special_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in SPECIAL_BLOCK:
        if expected is None:
            expected = {"code": "UNSUPPORTED_COMBINATION", "path": "subdivision.special_periods"}
        desc = (
            f"Invalid definition (fiscalclock 0.3.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", SPECIAL_SPEC, SPECIAL_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    return out


ERA_SPEC = "spec/definition-v1.md, naming eras (fiscalclock 0.3.0, ADR-0037), and spec/api-v1.md error catalogue"
ERA_CHECKED = "Manual reading of the 0.3.0 text of " + SPEC_BASE + "definition-v1.md (eras, Templates), 2026-12-06"
CHANGED_90 = "This vector replaces a 0.2.0 vector whose expected error changed in 0.3.0, as issue #90 and ADR-0037 explain"
ERAS = {"year_one": "元", "list": [{"name": "平成", "year_one": 1989, "first_year": 1989}, {"name": "令和", "year_one": 2019, "first_year": 2019}]}
era_fixed = edit(fixed, both(setp("naming.schemes.fy.eras", ERAS), setp("naming.schemes.fy.templates", {"year": "{era}{era_year}年度"})))
EP = "naming.schemes.fy"

ERA_BLOCK = [
    ("eras-not-object", edit(nrf, setp("naming.schemes.nrf.eras", [])), {"code": "INVALID_TYPE", "path": "naming.schemes.nrf.eras"}, "eras",
     "eras is an object with year_one and list. " + CHANGED_90 + ", definition-unsupported-feature-eras, which expected UNSUPPORTED_FEATURE"),
    ("era-placeholder-without-eras", edit(fixed, setp("naming.schemes.fy.templates.year", "{era}{era_year}年度")), {"code": "INVALID_TEMPLATE", "path": EP + ".templates.year"}, "templates",
     "{era} and {era_year} need an eras table in the scheme; without one they are INVALID_TEMPLATE"),
    ("era-without-era-year", edit(era_fixed, setp("naming.schemes.fy.templates.year", "{era}{yyyy}")), {"code": "INVALID_TEMPLATE", "path": EP + ".templates.year"}, "templates",
     "{era} and {era_year} are allowed only together"),
    ("eras-year-one-empty", edit(era_fixed, setp("naming.schemes.fy.eras.year_one", "")), {"code": "INVALID_VALUE", "path": EP + ".eras.year_one"}, "eras",
     "eras.year_one is a non-empty string"),
    ("eras-list-empty", edit(era_fixed, setp("naming.schemes.fy.eras.list", [])), {"code": "INVALID_VALUE", "path": EP + ".eras.list"}, "eras",
     "eras.list has at least one era"),
    ("eras-duplicate-name", edit(era_fixed, setp("naming.schemes.fy.eras.list.1.name", "平成")), {"code": "INVALID_VALUE", "path": EP + ".eras.list[1].name"}, "eras",
     "Era names are unique in the list"),
    ("eras-first-year-before-year-one", edit(era_fixed, setp("naming.schemes.fy.eras.list.1.first_year", 2018)), {"code": "INVALID_VALUE", "path": EP + ".eras.list[1].first_year"}, "eras",
     "An era's first_year is at least its year_one"),
    ("eras-first-year-not-increasing", edit(era_fixed, setp("naming.schemes.fy.eras.list.1", {"name": "令和", "year_one": 1980, "first_year": 1989})), {"code": "INVALID_VALUE", "path": EP + ".eras.list[1].first_year"}, "eras",
     "first_year strictly increases along the list"),
    ("eras-missing-list", edit(era_fixed, delp("naming.schemes.fy.eras.list")), {"code": "MISSING_FIELD", "path": EP + ".eras.list"}, "eras",
     "eras.list is required"),
]


def era_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in ERA_BLOCK:
        desc = (
            f"Invalid definition (fiscalclock 0.3.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", ERA_SPEC, ERA_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    return out


# 0.4.0: limits on label text (ADR-0045) -------------------------------------------------------------------
LIMIT_SPEC = "spec/definition-v1.md, naming, Templates and Eras (fiscalclock 0.4.0, ADR-0045)"
LIMIT_CHECKED = "Manual reading of the 0.4.0 text of " + SPEC_BASE + "definition-v1.md (naming, Templates, Eras), 2026-12-17"
FY_SCHEME = scheme("start", {"year": "FY{yyyy}"})

LIMIT_BLOCK = [
    ("template-257-characters", edit(fixed, setp("naming.schemes.fy.templates.year", "{yyyy}" + "x" * 251)), {"code": "INVALID_VALUE", "path": EP + ".templates.year"}, "templates",
     "A template has at most 256 characters"),
    ("era-name-257-characters", edit(era_fixed, setp("naming.schemes.fy.eras.list.1.name", "令" * 257)), {"code": "INVALID_VALUE", "path": EP + ".eras.list[1].name"}, "eras",
     "An era name has at most 256 characters"),
    ("eras-year-one-257-characters", edit(era_fixed, setp("naming.schemes.fy.eras.year_one", "元" * 257)), {"code": "INVALID_VALUE", "path": EP + ".eras.year_one"}, "eras",
     "eras.year_one has at most 256 characters"),
    ("33-schemes", edit(fixed, setp("naming.schemes", {"fy": FY_SCHEME} | {f"s{i}": FY_SCHEME for i in range(32)})), {"code": "INVALID_VALUE", "path": "naming.schemes"}, "naming",
     "schemes has at most 32 schemes"),
    ("long-scheme-name-not-read", edit(fixed, setp("naming.schemes." + "s" * 33, {"colour": "red"})), {"code": "INVALID_VALUE", "path": "naming.schemes." + "s" * 33}, "naming",
     "A scheme whose name is longer than 32 characters is not read further, so its unknown and missing fields are not reported"),
]


def limit_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in LIMIT_BLOCK:
        desc = (
            f"Invalid definition (fiscalclock 0.4.0). Spec rule, paraphrased: {rule}. The complete error list is asserted "
            "(code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", LIMIT_SPEC, LIMIT_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))

    # 32 year labels of 49 era names of 256 characters each: about 400 kB a day, so 128 MiB is passed within a year.
    eras = {"year_one": "1", "list": [{"name": "e" * 256, "year_one": 1, "first_year": 1}]}
    wide = scheme("start", {"year": "{era_year}" + "{era}" * 49}) | {"eras": eras}
    defn = fixed_date(1, 1, "monday", {"default": "s0", "schemes": {f"s{i}": wide for i in range(32)}})
    cal = Calendar(defn)
    cases = [validate_case(defn)]
    cases += [runtime(cal, op, {"start": "2024-01-01", "end_exclusive": "2025-01-01"}, "INVALID_ARGUMENT") for op in ("dimension", "dimension_csv")]
    desc = (
        "A valid definition at the limits for schemes and era names, with templates of 255 characters, whose label columns for 2024 hold more than "
        "128 MiB of text: dimension and dimension_csv are INVALID_ARGUMENT at end_exclusive. The oracle adds up the bytes."
    )
    src = source("errors", "spec/api-v1.md, dimension (fiscalclock 0.4.0, ADR-0045); expected values computed by conformance/generators/fiscal_oracle.py", RUNTIME_CHECKED, CATALOGUE_URL)
    out.append(vector("runtime-dimension-label-text", desc, src, defn, cases))
    return out


def anchored_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in ANCHORED_BLOCK:
        desc = (
            f"Invalid definition (fiscalclock 0.3.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", ANCHORED_SPEC, ANCHORED_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    return out


def stub_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in STUB_BLOCK:
        desc = (
            f"Invalid definition (fiscalclock 0.3.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", STUB_SPEC, STUB_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    for name, defn, expected, rule in STUB_CROSS:
        got = [e.expect_error() for e in Calendar(defn).change_errors()]
        assert got == as_list(expected), (name, got)
        desc = (
            "Invalid definition (fiscalclock 0.3.0), rejected by the cross-block checks, which run only when the definition has no block-level "
            f"error. {rule}. The anchors are illustrative. The complete error list is asserted (code and path of each error, sorted by path, then code)."
        )
        src = source("errors", STUB_SPEC, STUB_CHECKED + "; conformance/generators/fiscal_oracle.py Calendar.change_errors gives the same codes, paths and order (asserted)", DEFINITION_URL + "#cross-block-checks")
        out.append(vector(f"definition-{name}", desc, src, defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    return out


def table_error_vectors() -> list[dict]:
    out = []
    for name, defn, expected, anchor, rule in TABLE_BLOCK:
        desc = (
            f"Invalid definition (fiscalclock 0.3.0). Spec rule, paraphrased: {rule}. The definition has no other error, so the complete "
            "error list is asserted (code and path of each error, sorted by path, then code)."
        )
        out.append(vector(f"definition-{name}", desc, source("errors", TABLE_SPEC, TABLE_CHECKED, f"{DEFINITION_URL}#{anchor}"), defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    for name, defn, expected, rule in TABLE_CROSS:
        got = [e.expect_error() for e in Calendar(defn).change_errors()]
        assert got == as_list(expected), (name, got)
        desc = (
            "Invalid definition (fiscalclock 0.3.0), rejected by the cross-block checks, which run only when the definition has no block-level "
            f"error. {rule}. The dates are illustrative. The complete error list is asserted (code and path of each error, sorted by path, then code)."
        )
        src = source("errors", TABLE_SPEC, TABLE_CROSS_CHECKED, DEFINITION_URL + "#cross-block-checks")
        out.append(vector(f"definition-{name}", desc, src, defn, [{"op": "validate", "args": {}, "expect_error": as_list(expected)}]))
    for name, defn, code, years, why in TABLE_NAMING:
        cal = Calendar(defn)
        assert not cal.change_errors(), name
        got = [e.expect_error() for e in cal.naming_errors()]
        assert got == [{"code": code, "path": "naming.schemes.fy.year_number", "details": {"years": years}}], (name, got)
        desc = f"Invalid definition (fiscalclock 0.3.0). {why}. Year numbering runs over the years the table covers. The complete error list is asserted (code, path and details)."
        src = source("errors", "spec/definition-v1.md, Year numbers must be unique and type table (fiscalclock 0.3.0)",
                     TABLE_CHECKED + "; fiscal_oracle.py Calendar.naming_errors scans every fiscal year the table covers (asserted)", YEAR_NUMBERS_URL)
        out.append(vector(f"definition-{name}", desc, src, defn, [{"op": "validate", "args": {}, "expect_error": got}]))
    return out


def build() -> list[dict]:
    return invalid_definition_vectors() + naming_error_vectors() + runtime_vectors() + history_error_vectors() + table_error_vectors() + stub_error_vectors() + anchored_error_vectors() + special_error_vectors() + era_error_vectors() + limit_error_vectors()


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"errors": build}
