# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The ``fiscalclock`` namespace of Polars Series and expressions (ADR-0057).

Importing this module registers it; ``import fiscalclock`` does not import it,
or Polars. The calendar is passed on each use::

    import fiscalclock.polars

    dates.fiscalclock.locate(calendar)
    frame.select(pl.col("sold_on").fiscalclock.locate(calendar))

Type checkers cannot see registered namespaces, so typed code can construct
``FiscalSeries(dates)`` and ``FiscalExpr(pl.col("sold_on"))`` instead; they are
the same.
"""

from __future__ import annotations

import polars as pl

from . import FiscalCalendar

__all__ = ["FiscalExpr", "FiscalSeries"]


@pl.api.register_series_namespace("fiscalclock")
class FiscalSeries:
    """Fiscal values for a Series of dates."""

    def __init__(self, series: pl.Series) -> None:
        self._series = series

    def locate(self, calendar: FiscalCalendar) -> pl.DataFrame:
        """``FiscalCalendar.locate_arrow`` as a DataFrame, one row per date."""
        return pl.DataFrame(calendar.locate_arrow(self._series))


@pl.api.register_expr_namespace("fiscalclock")
class FiscalExpr:
    """Fiscal values for an expression of dates, in eager and lazy frames."""

    def __init__(self, expr: pl.Expr) -> None:
        self._expr = expr

    def locate(self, calendar: FiscalCalendar) -> pl.Expr:
        """The columns of ``FiscalCalendar.locate_arrow`` as one struct column.

        It keeps the name of the dates. Take one column with
        ``.struct.field("week")``, or all with ``unnest`` on the frame. A null
        date gives a struct whose fields are all null.

        Polars may pass the dates in parts, so the row in the path of an error,
        ``dates[i]``, counts from the start of a part, not of the column.
        """

        def located(dates: pl.Series) -> pl.Series:
            return FiscalSeries(dates).locate(calendar).to_struct(dates.name)

        columns = located(pl.Series(dtype=pl.Date)).dtype
        return self._expr.map_batches(located, return_dtype=columns, is_elementwise=True)
