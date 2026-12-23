# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The ``fiscalclock`` accessor of pandas Series (ADR-0052).

Importing this module registers it; ``import fiscalclock`` does not import it,
or pandas. The calendar is passed on each use::

    import fiscalclock.pandas

    dates.fiscalclock.dimension(calendar)

Type checkers cannot see registered accessors, so typed code can construct
``FiscalAccessor(dates)`` instead; the two are the same.
"""

from __future__ import annotations

import csv as _csv
import datetime as _dt
import json as _json
from typing import Optional, get_type_hints

import pandas as pd

from . import ErrorCode, FiscalCalendar, FiscalclockError, _core, _DimensionColumns

__all__ = ["FiscalAccessor"]

_DTYPES: dict[type, str] = {int: "Int64", bool: "boolean", str: "string"}


def _error(code: ErrorCode, message: str, hint: str) -> FiscalclockError:
    return FiscalclockError(
        [{"code": code, "path": "date", "message": message, "hint": hint, "details": None}]
    )


def _timestamp() -> FiscalclockError:
    return FiscalclockError(_json.loads(_core.timestamp_rejected("date"))["errors"])


def _civil_dates(series: pd.Series) -> list[Optional[_dt.date]]:
    """The civil date of each value, ``None`` where it is missing."""
    if series.dtype.kind == "M":  # datetime64, numpy or Arrow
        if series.dt.tz is not None:
            raise _timestamp()
        present = series.dropna()
        if (present != present.dt.normalize()).any():
            raise _timestamp()
        if not present.dt.year.between(_dt.MINYEAR, _dt.MAXYEAR).all():
            raise _error(
                "OUT_OF_RANGE",
                "the year is outside 1 to 9999",
                "check the column for placeholder values",
            )
        return [None if pd.isna(v) else v for v in series.dt.date]
    dates: list[Optional[_dt.date]] = []
    for value in series:
        if pd.api.types.is_scalar(value) and pd.isna(value):
            dates.append(None)
        elif isinstance(value, _dt.datetime):  # includes pandas Timestamp
            raise _timestamp()
        elif type(value) is _dt.date:
            dates.append(value)
        else:
            raise _error(
                "INVALID_ARGUMENT",
                f"a value of type {type(value).__name__} is not a date",
                "pass a datetime64 column or datetime.date objects; parse strings with pandas.to_datetime",
            )
    return dates


@pd.api.extensions.register_series_accessor("fiscalclock")
class FiscalAccessor:
    """Fiscal values for a Series of civil dates."""

    def __init__(self, series: pd.Series) -> None:
        self._series = series

    def dimension(self, calendar: FiscalCalendar) -> pd.DataFrame:
        """The ``dimension`` row of each date, on the Series' index.

        The columns are those of ``FiscalCalendar.dimension``, with dates as
        ISO strings; numbers are ``Int64``, flags ``boolean`` and text
        ``string``. A missing date gives a row of ``<NA>``.

        A ``datetime64`` value is read as the date it shows: it must have no
        time zone and no time of day, or the call raises
        ``TIMESTAMP_REJECTED``. The dates must lie within 146,097 days of each
        other, the limit of one ``dimension`` call.
        """
        dates = _civil_dates(self._series)
        present = [d for d in dates if d is not None]
        # An empty range skips the range check and gives the header alone.
        header = calendar.dimension_csv("2000-01-01", "2000-01-01")
        columns = next(_csv.reader(header.splitlines()))
        first = min(present, default=None)
        rows = []
        if first is not None:
            last = max(present)
            if last == _dt.date.max:  # no day follows it; the core reports it
                calendar.locate(last)
            rows = calendar.dimension(first, last + _dt.timedelta(days=1))
        hints = get_type_hints(_DimensionColumns)
        table = pd.DataFrame(rows, columns=columns).astype(
            {name: _DTYPES[hints.get(name, str)] for name in columns}
        )
        # The rows are consecutive days from `first`; -1 matches no row.
        out = table.reindex(
            [-1 if d is None or first is None else (d - first).days for d in dates]
        )
        out.index = self._series.index
        return out
