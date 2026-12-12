# Upgrading from 0.3 to 0.4

0.4 has two breaking changes. Neither changes a date, a period or a label that 0.3 computed:

1. The npm and Python packages give closed and named types ([ADR-0030](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0030-type-safe-public-api-in-every-package)). Code that runs today keeps running; code that relied on the wider types may no longer type-check.
2. `dimension` and `dimension_csv` add eleven columns ([ADR-0042](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0042-dimension-columns-for-0-4)). Code that reads columns by position must be updated.

Everything else in 0.4 is new and listed in the [changelog](../CHANGELOG.md).

## Trying the release candidate

Release candidates are pre-releases, which package managers skip unless asked:

```sh
pip install --pre "fiscalclock==0.4.0rc1"
npm install fiscalclock@next
cargo add fiscalclock@=0.4.0-rc.1
```

PyPI spells the version `0.4.0rc1` ([PEP 440](https://peps.python.org/pep-0440/#pre-releases)); crates.io and npm spell it `0.4.0-rc.1` ([SemVer](https://semver.org/spec/v2.0.0.html#spec-item-9)). Cargo selects a pre-release only when the requirement names one ([Cargo book](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html#pre-releases)).

## Types in Python

`dimension` returns `list[DimensionRow]`, a `TypedDict` per row, instead of `list[dict[str, Any]]`, and an error's `code` is the `ErrorCode` literal type instead of `str`. Under `mypy --strict`, 0.3 code like this now fails:

```python
from typing import Any

rows: list[dict[str, Any]] = cal.dimension("2024-02-04", "2025-02-02")
# error: Incompatible types in assignment

try:
    cal.locate("2024-02-30")
except fiscalclock.FiscalclockError as e:
    if e.code == "INVALID_DATES":  # error: Non-overlapping equality check
        ...
```

Use the named type, and the codes from the [error catalogue](../spec/api-v1.md):

```python
from fiscalclock import DimensionRow

rows: list[DimensionRow] = cal.dimension("2024-02-04", "2025-02-02")

try:
    cal.locate("2024-02-30")
except fiscalclock.FiscalclockError as e:
    if e.code == "INVALID_DATE":
        ...
```

The same applies to `validate` (`ValidateOk` or `ValidateErrors`), `explain` (`Explanation`) and error `details`. Period arguments take a `Period` or a `PeriodRef`, a dictionary with `level`, `year` and, below a year, `index`.

## Types in TypeScript

`dimension` returns `DimensionRow[]` instead of `Record<string, unknown>[]`, and `FiscalclockError.code` is the `ErrorCode` union instead of `string`. Under `strict`, 0.3 code like this now fails:

```ts
const rows: Record<string, unknown>[] = cal.dimension("2024-02-04", "2025-02-02");
// error TS2322: Index signature for type 'string' is missing in type 'DimensionRow'.

if (e instanceof FiscalclockError && e.code === "INVALID_DATES") {
  // error TS2367: This comparison appears to be unintentional
}
```

Use the named type:

```ts
import { FiscalCalendar, FiscalclockError, type DimensionRow } from "fiscalclock";

const rows: DimensionRow[] = cal.dimension("2024-02-04", "2025-02-02");

if (e instanceof FiscalclockError && e.code === "INVALID_DATE") {
  // ...
}
```

Both sets of examples were checked with the type checkers the project's CI runs: mypy 2.3.1 with `--strict`, and the TypeScript compiler pinned in `bindings/js/package-lock.json` with `strict`.

The `*_json` methods are unchanged: they still return the core's JSON as text.

## New dimension columns

`dimension` and `dimension_csv` add these columns after `week_is_extra_week` and before the label columns: `period_of_quarter`, `week_of_quarter`, `week_of_period`, `year_seq`, `quarter_seq`, `period_seq`, `week_seq`, `days_in_year`, `days_in_quarter`, `days_in_period` and `weeks_in_year`. [`spec/api-v1.md`](../spec/api-v1.md) defines each one.

- Code that reads rows by column name needs no change.
- A CSV loader with a fixed column list, or code that reads columns by position, must add the eleven columns. The label columns move eleven places to the right.
- In Rust, `DimensionRow` gains a public field for each new column that is not already in `Location`. Code that builds a `DimensionRow` itself, or takes one apart with a pattern that has no `..`, must add them.
- No value in an existing column changes.
