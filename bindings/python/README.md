# fiscalclock for Python

[![PyPI](https://img.shields.io/pypi/v/fiscalclock?label=PyPI)](https://pypi.org/project/fiscalclock/)
[![Python versions](https://img.shields.io/pypi/pyversions/fiscalclock)](https://pypi.org/project/fiscalclock/)
[![CI](https://github.com/Karthik-beta/fiscalclock/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Karthik-beta/fiscalclock/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-fiscalclock.karthik.nz-blue)](https://fiscalclock.karthik.nz/)
[![Licence: MIT OR Apache-2.0](https://img.shields.io/badge/licence-MIT%20OR%20Apache--2.0-blue)](#licence)

Python package for [fiscalclock](https://github.com/Karthik-beta/fiscalclock), a fiscal calendar engine. You describe a fiscal calendar as a JSON definition, and the package answers questions about it: which fiscal year, quarter, period and week a date falls in, the bounds of any period, labels such as `Q4 FY2023`, and a day-by-day date dimension.

The package has no built-in calendars. Every calendar is a definition you supply, in the format specified in [`spec/definition-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md).

All computation happens in the fiscalclock Rust core, compiled into this package. The Python layer only converts values, so results are identical to the Rust crate and the npm package.

Every release and what it changed is in the [changelog](https://github.com/Karthik-beta/fiscalclock/blob/main/CHANGELOG.md), and the [releases page](https://github.com/Karthik-beta/fiscalclock/releases) lists the latest release and any release candidate. The definition format and API are version 1 drafts and may change before 1.0.

## Install

```sh
pip install fiscalclock
```

Each release on PyPI has wheels for CPython 3.10 and later (one stable-ABI `cp310-abi3` wheel per platform) and for free-threaded CPython 3.14 (`cp314t`), as the release workflow ([`build.yml`](https://github.com/Karthik-beta/fiscalclock/blob/main/.github/workflows/build.yml)) builds them.

## Example

A 4-5-4 calendar whose year ends on the Saturday nearest 31 January:

```python
import datetime as dt
from fiscalclock import FiscalCalendar

definition = {
    "spec_version": 1,
    "year": {"type": "week_based",
             "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
    "week": {"starts_on": "sunday", "numbering": "contains_start"},
    "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                    "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
    "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
               "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}},
}
cal = FiscalCalendar(definition)

fy2023 = cal.period("year", 2023)
assert fy2023.start == dt.date(2023, 1, 29)
assert fy2023.last_day == dt.date(2024, 2, 3)
assert fy2023.weeks == 53

here = cal.locate(dt.date(2024, 2, 3))
assert cal.format(here.quarter) == "Q4 FY2023"
assert cal.parse("Q4 FY2023") == here.quarter
```

## API

`FiscalCalendar(definition)` takes a JSON string or a mapping, validates it once, and raises `FiscalclockError` if it is invalid. The operations are specified in [`spec/api-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md).

| Member | Returns |
| --- | --- |
| `locate(date)` | The `Location` of `date`: its year, quarter, period and week. |
| `locate_arrow(dates)` | A table: `locate` for every date of a Polars or pyarrow column (see [Columns of dates](#columns-of-dates)). |
| `period(level, year, index=None)` | The `Period` with those coordinates. Omit `index` for a year. |
| `shift(period, n)` | The `Period` `n` steps away at the same level. |
| `parent(period)` | The enclosing `Period` one level up. |
| `children(period, level)` | A `list[Period]` of the periods at `level` inside `period`. |
| `years(first, last)` | A `list[Period]` of the years numbered `first` to `last`, inclusive. |
| `format(period, scheme=None)` | The label, a `str`, under `scheme` or the default scheme. |
| `parse(label)` | The `Period` that `label` names. |
| `dimension(start, end_exclusive)` | A `list[dict]`, one row per day, with dates as ISO strings, ready for a data frame. |
| `dimension_csv(start, end_exclusive)` | The same rows as CSV text. |
| `overlapping(level, start, end_exclusive)` | The `Period`s at `level` that share a day with `[start, end_exclusive)`, in order. |
| `to_date(level, date)` | A `ToDate`: the `Period` at `level` containing `date`, its `start`, the day after `date` as `end_exclusive`, and `days`. |
| `trailing(level, date, n)` | The `n` `Period`s at `level` ending with the one containing `date`, oldest first. |
| `check(rows, ends)` | A `dict` with `rows` and `counts`: whether each row's `start` and `end` are those of the period its `label`, or its `level`, `year` and `index`, names. `ends` is `"inclusive"` or `"exclusive"` and has no default. |
| `explain(date)` | A `dict` with the rules applied to locate `date`, step by step. |
| `describe()` | A `dict` with `calendar_id` and `description`: the whole definition as one paragraph of English, for a person to confirm. |
| `call_json(op, args)` | The core's JSON text for operation `op` with the JSON text `args`. |
| `calendar_id` | A `str`: the first 16 hex digits of the SHA-256 of `canonical_json`. |
| `canonical_json` | A `str`: the canonical form of the definition. |

- `level` is `"year"`, `"quarter"`, `"period"` or `"week"`.
- `date`, `start` and `end_exclusive` are a `datetime.date` or an ISO `YYYY-MM-DD` string (see [Dates](#dates)).
- `period` is a `Period`, or a mapping with its `level`, `year` and `index`.
- `Period` and `Location` are frozen dataclasses with `datetime.date` fields. Every period is the half-open interval `[start, end_exclusive)`, and `last_day` is the day before `end_exclusive`.

The module also has three functions that take a definition on each call:

- `validate(definition)` takes a JSON string or a mapping and returns the validation result as a dict. It does not raise.
- `validate_json(definition)` takes definition text and returns the core's JSON text.
- `call_json(definition, op, args)` takes definition text, an operation name and argument text, and returns the core's JSON text.

Two functions take no definition:

- `infer(year_ends, quarter_ends=())` returns `{"candidates": [...]}`, every definition of the [covered shapes](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md#infer) that gives all of those last days. Each candidate's `undetermined` lists the fields that the dates cannot decide, whose values are placeholders.
- `infer_json(args)` is `infer` on argument text, and returns the core's JSON text.

The JSON text from `call_json` and `validate_json` is exactly what the core produces, byte for byte the same as in Rust and JavaScript:

```python
import json
from fiscalclock import call_json

args = '{"period":{"level":"quarter","year":2023,"index":4}}'
print(cal.call_json("format", args))
print(call_json(json.dumps(definition), "format", args))
# {"label":"Q4 FY2023","scheme":"fy"}
# {"label":"Q4 FY2023","scheme":"fy"}
```

## Columns of dates

`locate_arrow` locates a whole column in one call. It takes a Polars `Series` and returns a Polars `DataFrame`, or takes a pyarrow `Array` or `ChunkedArray` of type date32 and returns a pyarrow `Table`. Neither library is a dependency of this package. Convert a column of another library first: `polars.Series(column)` and `pyarrow.chunked_array(column)` read any object with the [Arrow PyCapsule Interface](https://arrow.apache.org/docs/format/CDataInterface/PyCapsuleInterface.html).

```python
import polars as pl

sold_on = pl.Series("sold_on", [dt.date(2023, 1, 29), None, dt.date(2024, 2, 3)])
rows = pl.DataFrame(cal.locate_arrow(sold_on))
assert rows["week"].to_list() == [1, None, 53]
```

The rows are in the order of the dates, and a null date gives a row of nulls. The columns are the fields of `Location`:

| Columns | Type |
| --- | --- |
| `date` | date32 |
| `fiscal_year`, `quarter`, `period`, `week` | int32 |
| `day_of_year`, `day_of_quarter`, `day_of_period`, `day_of_week` | int32 |
| `<level>_start`, `<level>_end_exclusive`, `<level>_last_day` for each level | date32 |
| `year_has_extra_week`, `quarter_has_extra_week`, `period_has_extra_week`, `week_is_extra_week` | bool |
| `days_in_year`, `days_in_quarter`, `days_in_period`, `days_in_week` | int32 |
| `year_weeks`, `quarter_weeks`, `period_weeks`, `week_weeks` | int32, null where `Period.weeks` is `None` |

A timestamp column raises `TIMESTAMP_REJECTED`, and any other type `INVALID_ARGUMENT`, both at `dates`. Convert the column to the dates you mean first. The first date outside the calendar's supported range raises `OUT_OF_RANGE` at `dates[i]`, where `i` is its row, counted from 0 across all chunks. There are no label columns: join the rows of `dimension` on the date for those.

One call takes at most 10,000,000 rows, because the whole result, about 120 bytes per row, is in memory at once, and pyarrow can need more than twice that while a chunk is converted. A longer column raises `INVALID_ARGUMENT` at `dates`: locate it in slices.

### Polars

`pip install "fiscalclock[polars]"` adds a `fiscalclock` namespace to Polars Series and expressions. It is registered when you import `fiscalclock.polars`; `import fiscalclock` alone never imports Polars. It needs Python 3.11 or later, as Polars 2.2 does. The calendar is passed on each use:

```python
import fiscalclock.polars

rows = sold_on.fiscalclock.locate(cal)

sales = pl.LazyFrame({"sold_on": sold_on})
at = pl.col("sold_on").fiscalclock.locate(cal)
weeks = sales.with_columns(at.struct.field("fiscal_year", "week")).collect()
assert weeks["week"].to_list() == [1, None, 53]
```

On a Series, `locate` gives the table above as a DataFrame. On an expression it gives one struct column with the same fields, in eager and lazy frames. Polars may pass a lazy column in parts, and then `i` in `dates[i]` counts from the start of the part. Type checkers cannot see the namespace, so typed code can write `fiscalclock.polars.FiscalExpr(pl.col("sold_on")).locate(cal)`, and `FiscalSeries` for a Series.

## pandas

`pip install "fiscalclock[pandas]"` adds a `fiscalclock` accessor to pandas Series. It is registered when you import `fiscalclock.pandas`; `import fiscalclock` alone never imports pandas. The calendar is passed on each use:

```python
import pandas as pd
import fiscalclock.pandas

sales = pd.DataFrame({"sold_on": pd.to_datetime(["2023-01-29", "2024-02-03", None])})
rows = sales["sold_on"].fiscalclock.dimension(cal)
```

`rows` has the columns of `dimension` (`fiscal_year`, `quarter`, `period`, `week`, the label columns and so on) on the Series' index, so `sales.join(rows[["fiscal_year", "quarter"]])` adds them. Numbers are `Int64`, flags `boolean`, and dates and labels `string`; a missing date gives a row of `<NA>`.

A `datetime64` value is read as the date it shows. A value with a time zone or a time of day raises `TIMESTAMP_REJECTED`: convert it to the date you mean first. A column of `datetime.date` objects also works. The dates in one Series must lie within 146,097 days (400 years) of each other, the limit of one `dimension` call. Type checkers cannot see the accessor, so typed code can write `fiscalclock.pandas.FiscalAccessor(series).dimension(cal)`.

## Coming from fiscalyear

`fiscalclock.compat.fiscalyear` has the classes of the [fiscalyear](https://github.com/adamjstewart/fiscalyear) package, computed by fiscalclock. There is no global setup: you make a calendar and use its classes.

```python
from fiscalclock.compat import fiscalyear

fy = fiscalyear.calendar("previous", 10, 1)  # start_year, start_month, start_day
quarter = fy.FiscalYear(2017).q3
assert str(quarter) == "FY2017 Q3"
assert quarter.start == dt.date(2017, 4, 1)
assert quarter.end == dt.date(2017, 6, 30)
```

There are no times of day, no `FiscalDateTime` and no `today()`, `now()` or `current()`. [ADR-0049](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0049-fiscalyear-compatibility-module) lists every difference.

## Errors

`FiscalclockError` is a `ValueError`. Its `code`, `path`, `message`, `hint` and `details` describe the first error, and `errors` holds every error as a dict, because validation can report several. `message` is the core's message; `str(error)` combines the code, path, message and hint. Match on `code` and `path`, not on the wording of `message` or `hint`. The codes are listed in the [error catalogue](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md#error-catalogue).

When a label matches more than one period, `parse` raises `AMBIGUOUS_LABEL` with every candidate in `details["candidates"]`, and never picks one:

```python
from fiscalclock import FiscalclockError

two_schemes = FiscalCalendar({**definition, "naming": {"default": "by_start", "schemes": {
    "by_start": {"year_number": "start", "templates": {"year": "FY{yyyy}"}},
    "by_end": {"year_number": "end", "templates": {"year": "FY{yyyy}"}},
}}})

try:
    two_schemes.parse("FY2024")
except FiscalclockError as error:
    print(error.code, error.path)
    for candidate in error.details["candidates"]:
        print(candidate["scheme"], candidate["period"]["start"])
# AMBIGUOUS_LABEL label
# by_end 2023-01-29
# by_start 2024-02-04
```

## MCP server

From version 0.5.0 the package also has a `fiscalclock-mcp` command, an MCP server that lets an AI agent validate a calendar and look up its dates and periods: `uvx --from fiscalclock fiscalclock-mcp`. The repository's `docs/mcp.md` has the configuration for common clients.

## Dates

Date arguments accept only an object whose type is exactly `datetime.date`, or an ISO `YYYY-MM-DD` string. A `datetime.datetime`, including a pandas `Timestamp`, raises `FiscalclockError` with code `TIMESTAMP_REJECTED`, because the calendar day of a timestamp depends on the time zone. Convert it to a date in the time zone you mean first.

## How the results are checked

- Shared conformance vectors are run by the Rust, Python and npm test suites. Expected results come from cited sources or from independent generators, never from fiscalclock itself. See [`conformance/`](https://github.com/Karthik-beta/fiscalclock/tree/main/conformance).
- Week-based years are checked against Python's `date.isocalendar()` for every year from 1600 to 2399 ([`oracle_vectors.py`](https://github.com/Karthik-beta/fiscalclock/blob/main/conformance/generators/oracle_vectors.py)), and a slow day-by-day reference implementation is compared with the core for every date from 1900 to 2200 ([`differential.rs`](https://github.com/Karthik-beta/fiscalclock/blob/main/crates/core/tests/differential.rs)).
- [Property tests](https://github.com/Karthik-beta/fiscalclock/blob/main/crates/core/tests/properties.rs) check that periods tile and nest, and that `shift` and `format`/`parse` round-trip.
- Every night and before each release, [CI](https://github.com/Karthik-beta/fiscalclock/blob/main/.github/workflows/ci.yml) runs all vectors through Rust on Linux and through the Python and npm packages on Linux, macOS and Windows, and requires the 14 raw outputs to match the Rust output byte for byte. A pull request that changes a file these jobs read compares fewer versions on the same three systems.

## Supply chain

This package is built and published by the [release workflow](https://github.com/Karthik-beta/fiscalclock/blob/main/.github/workflows/release.yml) from a version tag on `main`, after a smoke test of the built packages on Linux, macOS and Windows and the maintainer's approval. Every release file has a [build provenance attestation](https://github.com/Karthik-beta/fiscalclock/attestations). To check a wheel or sdist downloaded from PyPI or the GitHub release:

```sh
gh attestation verify <file> --repo Karthik-beta/fiscalclock
```

Report vulnerabilities privately as described in [SECURITY.md](https://github.com/Karthik-beta/fiscalclock/blob/main/SECURITY.md). Changes are listed in the [changelog](https://github.com/Karthik-beta/fiscalclock/blob/main/CHANGELOG.md).

## Licence

Licensed under either of [Apache License, Version 2.0](https://github.com/Karthik-beta/fiscalclock/blob/main/LICENSE-APACHE) or [MIT licence](https://github.com/Karthik-beta/fiscalclock/blob/main/LICENSE-MIT), at your option.
