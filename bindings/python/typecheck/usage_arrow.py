# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Consumer-side type check of ``locate_arrow`` with Polars, as ``usage.py`` is for the rest."""

from __future__ import annotations

import polars as pl

from fiscalclock import ArrowColumn, FiscalCalendar, LocateColumns


def bulk(cal: FiscalCalendar, dates: pl.Series) -> pl.DataFrame:
    column: ArrowColumn = dates
    located: LocateColumns = cal.locate_arrow(column)
    cal.locate_arrow(["2024-02-03"])  # type: ignore[arg-type]
    located.week  # type: ignore[attr-defined]
    return pl.DataFrame(located)
