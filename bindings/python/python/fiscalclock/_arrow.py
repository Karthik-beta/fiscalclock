# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""``FiscalCalendar.locate_arrow`` (ADR-0057): converts a Polars or pyarrow column
to bytes and the core's results back, with the public API of that library.

It imports neither library: a column of one means that the caller did.
"""

from __future__ import annotations

import json
import sys
from array import array
from typing import Any

from . import FiscalclockError, _fiscalclock

_MAX_ROWS = 10_000_000  # The result takes about 120 bytes per row.
_PART = 100_000  # Converting to Polars takes several times the memory of the result.
# What `locate_days` in src/columns.rs reads and writes for a null. No date32 is
# the first, as it needs 64 bits, and no result is the second.
_NULL_DAY = -(2**63)
_NULL = -(2**31)


def locate_column(calendar: _fiscalclock.Calendar, dates: Any) -> Any:
    pl, pa = sys.modules.get("polars"), sys.modules.get("pyarrow")
    if pl is not None and isinstance(dates, pl.Series):
        _check(dates, dates.dtype, dates.dtype == pl.Date, dates.dtype == pl.Datetime)
        starts = range(0, max(len(dates), 1), _PART)
        return pl.concat([_locate_polars(pl, calendar, dates[at : at + _PART], at) for at in starts])
    if pa is not None and isinstance(dates, (pa.Array, pa.ChunkedArray)):
        _check(dates, dates.type, pa.types.is_date32(dates.type), pa.types.is_timestamp(dates.type))
        return _locate_pyarrow(pa, calendar, dates)
    raise _invalid(
        f"dates is a {type(dates).__name__}, not a Polars Series or a pyarrow Array or ChunkedArray",
        "convert an Arrow column of another library with polars.Series(dates) or pyarrow.chunked_array(dates)",
    )


def _invalid(message: str, hint: str) -> FiscalclockError:
    return FiscalclockError([{"code": "INVALID_ARGUMENT", "path": "dates", "message": message, "hint": hint}])


def _check(dates: Any, dtype: Any, is_date: bool, is_timestamp: bool) -> None:
    if is_timestamp:
        raise FiscalclockError(json.loads(_fiscalclock.timestamp_rejected("dates"))["errors"])
    if not is_date:
        raise _invalid(f"dates is a column of {dtype}, not of date32", "convert it to a column of dates")
    if len(dates) > _MAX_ROWS:
        raise _invalid("dates has more than 10,000,000 rows", "locate the column in slices")


def _locate(calendar: _fiscalclock.Calendar, days: bytes, first_row: int) -> list[tuple[str, str, bytes]]:
    columns, errors = calendar.locate_days(days, first_row)
    if columns is None:
        raise FiscalclockError(json.loads(errors or "")["errors"])
    return columns


def _locate_polars(pl: Any, calendar: _fiscalclock.Calendar, dates: Any, first_row: int) -> Any:
    # Polars gives out its buffers only through numpy or pyarrow, so this passes through a list.
    days = array("q", dates.to_physical().cast(pl.Int64).fill_null(_NULL_DAY).to_list())
    columns = _locate(calendar, days.tobytes(), first_row)
    types = {"date": pl.Date, "int": pl.Int32, "bool": pl.Boolean}
    # Each column is one binary value, read as an array of all its rows.
    rows = pl.Array(pl.Int32, len(dates))
    return pl.DataFrame({name: [values] for name, _, values in columns}).select(
        pl.col(name)
        .bin.reinterpret(dtype=rows, endianness=sys.byteorder)
        .arr.explode()
        .replace(_NULL, None)
        .cast(types[kind])
        for name, kind, _ in columns
    )


def _locate_pyarrow(pa: Any, calendar: _fiscalclock.Calendar, dates: Any) -> Any:
    import pyarrow.compute as pc

    types = {"date": pa.date32(), "int": pa.int32(), "bool": pa.bool_()}
    # Made once, because pyarrow takes over a millisecond to convert a Python value.
    marker, null = pa.scalar(_NULL, pa.int32()), pa.scalar(None, pa.int32())
    batches: list[Any] = []
    first_row = 0
    chunks = dates.chunks if isinstance(dates, pa.ChunkedArray) else [dates]
    for chunk in chunks or [pa.array([], pa.date32())]:
        days = chunk.cast(pa.int32()).cast(pa.int64()).fill_null(_NULL_DAY)
        buffer = days.buffers()[1].slice(8 * days.offset, 8 * len(days))
        names, arrays = [], []
        for name, kind, values in _locate(calendar, buffer.to_pybytes(), first_row):
            ints = pa.Array.from_buffers(pa.int32(), len(chunk), [None, pa.py_buffer(values)])
            names.append(name)
            arrays.append(pc.if_else(pc.not_equal(ints, marker), ints, null).cast(types[kind]))
        batches.append(pa.RecordBatch.from_arrays(arrays, names))
        first_row += len(chunk)
    return pa.Table.from_batches(batches)
