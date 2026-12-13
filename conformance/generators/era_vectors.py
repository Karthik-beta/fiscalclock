# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Vectors for era naming: `naming.schemes.*.eras` with `{era}` and `{era_year}` (fiscalclock 0.3.0, ADR-0037).

The cited vector asserts Japanese fiscal-year labels that public sources print; the oracle vector covers the operations.
"""

from __future__ import annotations

from fiscal_oracle import Calendar
from history_vectors import checked_calendar
from oracle_vectors import oracle_source
from vectorlib import case, coords, fixed_date, naming, source, validate_case, vector

HEISEI = {"name": "平成", "year_one": 1989, "first_year": 1989}
REIWA = {"name": "令和", "year_one": 2019, "first_year": 2019}


def era_scheme(eras_list, templates: dict) -> dict:
    return {"year_number": "start", "templates": templates, "eras": {"year_one": "元", "list": eras_list}}


def japan_definition() -> dict:
    """1 April to 31 March, numbered by the start year. Scheme reiwa names the 2019 year 令和元年度; scheme heisei keeps 平成31年度."""
    year = {"year": "{era}{era_year}年度"}
    schemes = {
        "reiwa": era_scheme([HEISEI, REIWA], year),
        "heisei": era_scheme([HEISEI, {**REIWA, "first_year": 2020}], year),
    }
    return fixed_date(4, 1, "monday", naming(schemes, "reiwa"))


def agree(cal: Calendar, op: str, args: dict, subset: dict) -> dict:
    got = case(cal, op, args)["expect"]
    assert all(got[k] == v for k, v in subset.items()), (op, args, got, subset)
    return {"op": op, "args": args, "expect_subset": subset}


def japan_vector() -> dict:
    defn = japan_definition()
    cal = checked_calendar(defn)
    y2026, y2019 = {"start": "2026-04-01", "last_day": "2027-03-31"}, {"start": "2019-04-01", "last_day": "2020-03-31"}
    cases = [
        validate_case(defn),
        agree(cal, "period", {"level": "year", "year": 2026}, y2026),
        agree(cal, "format", {"period": coords("year", 2026)}, {"label": "令和8年度"}),
        agree(cal, "parse", {"label": "令和8年度"}, y2026),
        agree(cal, "format", {"period": coords("year", 2019)}, {"label": "令和元年度"}),
        agree(cal, "format", {"period": coords("year", 2019), "scheme": "heisei"}, {"label": "平成31年度"}),
        agree(cal, "parse", {"label": "令和元年度"}, y2019),
        agree(cal, "parse", {"label": "平成31年度"}, y2019),
    ]
    citation = (
        "Yamagata Labour Bureau (MHLW): \"令和8年度の雇用保険料率について\" with the period \"令和8年4月1日～令和9年3月31日\" (claim E089). "
        "Public Finance Act, article 11: \"国の会計年度は、毎年四月一日に始まり、翌年三月三十一日に終るものとする。\" (claim E090). City of Nagoya: "
        "\"改元日（5月1日）以降は、会計年度の名称を「平成31年度」から「令和元年度」としますが、改元日以前に作成した印刷物等は、「平成」のまま表示しています。\" "
        "(claim E091). Claims in research/evidence/claims.json."
    )
    checked = (
        "Quotes checked against the sources (research/evidence/check_quotes.py). The era years come from the cited labels: 令和8 is 2026 "
        "(E089, and the MLIT table it cites), so 令和 year 1 is 2019; 平成31 is the 2019 fiscal year (E091), so 平成 year 1 is 1989. "
        "fiscal_oracle.py agrees (asserted by the generator)"
    )
    desc = (
        "Fiscal-year labels by era, as Japan writes them. The year runs from 1 April to 31 March and is numbered by its start. Scheme reiwa labels the "
        "2019 fiscal year 令和元年度, as Nagoya does from the era change; scheme heisei, whose 令和 starts at 2020, keeps the earlier label "
        "平成31年度, so both labels of that year are formatted and parsed. Only the cited labels and dates are asserted."
    )
    url = "https://jsite.mhlw.go.jp/yamagata-roudoukyoku/koyouhoken-20260316.html"
    return vector("japan-era-fiscal-years", desc, source("cited", citation, checked, url), defn, cases)


def operations_vector() -> dict:
    templates = {"year": "{era}{era_year}年度", "quarter": "{era}{era_year}年度 第{q}四半期", "period": "{era}{era_year}年度 {pp}月期"}
    defn = fixed_date(4, 1, "monday", naming({"jp": era_scheme([HEISEI, REIWA], templates), "fy": {"year_number": "start", "templates": {"year": "FY{yyyy}"}}}, "jp"))
    cal = checked_calendar(defn)
    cases = [validate_case(defn)]
    for p in [coords("year", 1989), coords("year", 2018), coords("quarter", 2019, 1), coords("period", 2025, 12), coords("year", 1988)]:
        cases.append(case(cal, "format", {"period": p}))
    for label in ["令和7年度 第4四半期", "令和1年度", "令和01年度", "平成31年度", "平成元年度", "令和元年度 03月期", "昭和64年度", "令和0年度"]:
        cases.append(case(cal, "parse", {"label": label}))
    cases.append(case(cal, "dimension", {"start": "1989-03-30", "end_exclusive": "1989-04-02"}))
    desc = (
        "ILLUSTRATIVE templates with {era} and {era_year} at every level, over a 1 April year numbered by its start, with 平成 from 1989 "
        "and 令和 from 2019. Era year 1 is written 元; parse also reads unpadded digits, so 令和1年度 is the 2019 year, but not 01 or 0. A "
        "year before the first era is ERA_NOT_DEFINED from format and a null label in the dimension. A label whose era does not label its "
        "year number, such as 平成31年度 here, does not match."
    )
    return vector("era-naming", desc, oracle_source("fiscal_oracle.py: Calendar.era_of, _fill and parse"), defn, cases)


def build() -> list[dict]:
    return [operations_vector()]


def cited() -> list[dict]:
    return [japan_vector()]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build, "cited": cited}
