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
    DimensionRow,
    ErrorCode,
    Explanation,
    FiscalCalendar,
    FiscalclockError,
    Level,
    Location,
    Period,
    PeriodRef,
    ValidateResult,
    validate,
)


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

    explained: Explanation = cal.explain(day)
    step_level: Level = explained["steps"][0]["level"]
    print(as_text, step_level)
    explained["step"]  # type: ignore[typeddict-item]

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
