# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Times ``FiscalCalendar.locate_arrow`` and the ways to do the same without it.

It prints a Markdown table. Report-only: it has no thresholds. It needs the
installed package, and Polars from ``.github/requirements/arrow.txt``. Run with
``python -I bench/arrow.py``.
"""

import datetime as dt
import statistics
import time
from pathlib import Path

import polars as pl

import fiscalclock

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "examples"
ROWS = 100_000
FIRST, DAYS = dt.date(2020, 1, 1), 3653
SAMPLES = 5

# 7919 is prime, so neighbouring rows are far apart and every day comes up.
DATES = pl.Series("date", [FIRST + dt.timedelta(days=i * 7919 % DAYS) for i in range(ROWS)])


def loop(cal):
    located = [cal.locate(date) for date in DATES]
    return [(at.year.year, at.week.index) for at in located]


def join(cal):
    days = pl.DataFrame(cal.dimension(FIRST, FIRST + dt.timedelta(days=DAYS)))
    days = days.with_columns(pl.col("date").str.to_date())
    return DATES.to_frame().join(days, on="date", how="left", maintain_order="left")


def bulk(cal):
    return pl.DataFrame(cal.locate_arrow(DATES))


def years_and_weeks(result):
    return result if isinstance(result, list) else result.select("fiscal_year", "week").rows()


def main():
    print(f"{ROWS:,} dates from {DAYS:,} days; Polars {pl.__version__}; median of {SAMPLES} runs.\n")
    print("| Definition | Method | Time | Time per date |")
    print("| --- | --- | ---: | ---: |")
    for name in ("retail-4-5-4", "april-march"):
        cal = fiscalclock.FiscalCalendar((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
        want = None
        for method, run in (("`locate` in a loop", loop), ("`dimension`, then a join", join), ("`locate_arrow`", bulk)):
            times = []
            for _ in range(SAMPLES):
                started = time.perf_counter()
                result = run(cal)
                times.append(time.perf_counter() - started)
            got = years_and_weeks(result)
            want = want or got
            if got != want:
                raise SystemExit(f"{name}: {method} gives other years or weeks than the loop")
            seconds = statistics.median(times)
            print(f"| {name} | {method} | {seconds * 1e3:.1f} ms | {seconds / ROWS * 1e6:.2f} µs |")


if __name__ == "__main__":
    main()
