# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Consumer-side type check of the installed package (ADR-0030, rule 6).

Not run: CI type-checks it with ``mypy --strict``. Each line ending in
``# type: ignore[...]`` must fail to type-check; ``--strict`` turns an ignore
that is no longer needed into an error, so a type that widens fails CI.
"""

from __future__ import annotations

import datetime

from fiscalclock import (
    CheckResult,
    CheckRow,
    Description,
    DimensionRow,
    ErrorCode,
    Explanation,
    FiscalCalendar,
    FiscalclockError,
    InferResult,
    Level,
    Location,
    Period,
    PeriodRef,
    ToDate,
    ValidateResult,
    infer,
    validate,
)
from fiscalclock.compat import fiscalyear


def closed_types(cal: FiscalCalendar, err: FiscalclockError) -> None:
    level: Level = cal.period("year", 2025).level
    code: ErrorCode = err.code
    first: ErrorCode = err.errors[0]["code"]
    print(level, code, first)

    cal.period("month", 2025)  # type: ignore[arg-type]
    bad_level: Level = "Year"  # type: ignore[assignment]
    bad_code: ErrorCode = "NOT_A_CODE"  # type: ignore[assignment]
    widened: int = err.code  # type: ignore[assignment]
    print(bad_level, bad_code, widened)


def named_results(cal: FiscalCalendar) -> None:
    day = datetime.date(2025, 3, 1)
    loc: Location = cal.locate(day)
    per: Period = loc.period
    ref: PeriodRef = {"level": "quarter", "year": per.year, "index": 1}
    print(cal.shift(ref, 1), cal.children(per, "week"), cal.format(ref))

    rows: list[DimensionRow] = cal.dimension(day, "2025-03-08")
    fiscal_year: int = rows[0]["fiscal_year"]
    week_is_extra: bool = rows[0]["week_is_extra_week"]
    week_seq: int = rows[0]["week_seq"]
    label = rows[0].get("label_fy_year")
    print(fiscal_year, week_is_extra, label)
    rows[0]["fiscal_yaer"]  # type: ignore[typeddict-item]
    as_text: str = rows[0]["fiscal_year"]  # type: ignore[assignment]

    covered: list[Period] = cal.overlapping("week", day, "2025-04-01")
    so_far: ToDate = cal.to_date("quarter", day)
    last_four: list[Period] = cal.trailing("quarter", day, 4)
    print(covered, so_far.days, so_far.period.index, last_four)
    cal.trailing("month", day, 4)  # type: ignore[arg-type]
    cal.trailing("week", day, "4")  # type: ignore[arg-type]
    days_text: str = so_far.days  # type: ignore[assignment]
    print(days_text)

    dataset: list[CheckRow] = [
        {"label": "FY2025", "start": day, "end": "2026-02-28"},
        {"level": "quarter", "year": 2025, "index": 1, "start": day, "end": "2025-05-31"},
    ]
    checked: CheckResult = cal.check(dataset, "inclusive")
    for row in checked["rows"]:
        if row["status"] == "ambiguous":
            print(row["candidates"][0]["scheme"])
        elif row["status"] == "unknown":
            row["period"]["start"]  # type: ignore[index]
        else:
            last_day: str = row["period"]["last_day"]
            print(last_day)
    print(checked["counts"]["match"])
    cal.check(dataset)  # type: ignore[call-arg]
    cal.check(dataset, "last_day")  # type: ignore[arg-type]

    explained: Explanation = cal.explain(day)
    step_level: Level = explained["steps"][0]["level"]
    print(as_text, step_level)
    explained["step"]  # type: ignore[typeddict-item]

    described: Description = cal.describe()
    text: str = described["description"]
    inferred: InferResult = infer([day, "2026-02-28"], quarter_ends=["2025-05-31"])
    candidate = inferred["candidates"][0]
    if candidate["definition"]["year"]["type"] == "week_based":
        month: int = candidate["definition"]["year"]["anchor"]["month"]
        print(month)
    if candidate["diverges"] is not None:
        print(candidate["diverges"]["date"])
    print(text, FiscalCalendar(candidate["definition"]))
    infer([2025])  # type: ignore[list-item]
    candidate["undetermined"].append("year")  # type: ignore[arg-type]
    candidate["diverges"]["date"]  # type: ignore[index]

    result: ValidateResult = validate("{}")
    if "errors" in result:
        codes: list[ErrorCode] = [e["code"] for e in result["errors"]]
        details = result["errors"][0]["details"]
        if details is not None and "candidates" in details:
            scheme: str = details["candidates"][0]["scheme"]
            print(scheme)
        print(codes)
    else:
        calendar_id: str = result["calendar_id"]
        print(calendar_id)
        result["errors"]  # type: ignore[typeddict-item]

    cal.shift({"level": "quarter"}, 1)  # type: ignore[arg-type]


def compat_fiscalyear() -> None:
    fy: fiscalyear.Calendar = fiscalyear.calendar("previous", 10, 1)
    year: fiscalyear.FiscalYear = fy.FiscalYear(2017)
    quarter: fiscalyear.FiscalQuarter = year.q3.next_fiscal_quarter
    month: fiscalyear.FiscalMonth = fy.FiscalMonth(2017, 9).next_fiscal_month
    day: fiscalyear.FiscalDay = fy.FiscalDay(2017, 250).next_fiscal_day
    date: fiscalyear.FiscalDate = year.start
    civil: datetime.date = year.end
    number: int = date.fiscal_quarter
    print(quarter in year, month in year, day in year, civil, number)
    fiscalyear.calendar("next", 10, 1)  # type: ignore[arg-type]
    fiscalyear.calendar("same")  # type: ignore[call-arg]
    fy.FiscalQuarter(2017)  # type: ignore[call-arg]
    wrong: str = date.fiscal_year  # type: ignore[assignment]
    fy.FiscalDateTime  # type: ignore[attr-defined]
    print(wrong)
