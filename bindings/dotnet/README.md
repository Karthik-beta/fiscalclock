# fiscalclock for .NET

.NET package for [fiscalclock](https://github.com/Karthik-beta/fiscalclock), a fiscal calendar engine. You describe a fiscal calendar as a JSON definition, and the package answers questions about it: which fiscal year, quarter, period and week a date falls in, the bounds of any period, labels such as `Q4 FY2023`, and a day-by-day date dimension.

The package has no built-in calendars. Every calendar is a definition you supply, in the format specified in [`spec/definition-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md).

All computation happens in the fiscalclock Rust core, called through its [C ABI](https://github.com/Karthik-beta/fiscalclock/blob/main/crates/ffi/README.md). The C# code only converts values, so results are identical to the other packages. CI compares them byte for byte over the [conformance cases](https://github.com/Karthik-beta/fiscalclock/blob/main/conformance/README.md). The definition format and API are version 1 drafts and may change before 1.0.

## Install

The first release with this package is 0.6. From NuGet, if the package is listed there (as of 28 Dec 2026 it is not):

```sh
dotnet add package Fiscalclock
```

A release candidate needs `--prerelease` as well. Each [GitHub release](https://github.com/Karthik-beta/fiscalclock/releases) from 0.6 also carries the package as `Fiscalclock.<version>.nupkg`. Save it in a folder and add `--source <folder>` to the command. [Verify a release download](https://github.com/Karthik-beta/fiscalclock/blob/main/SECURITY.md#verify-a-release-download) explains how to check where it was built.

It needs .NET 10 or later, and has no NuGet dependencies. It holds the native library for these platforms, and CI runs its tests on each:

| Platform | Needs |
| --- | --- |
| Linux x86_64 and arm64 | glibc 2.34 or later, so not Alpine Linux, which uses musl |
| macOS arm64 | |
| Windows x86_64 | |

To build it from source for the machine you are on, you need Rust 1.85 or later and the .NET 10 SDK. From a clone of the repository:

```sh
cargo build --release --locked -p fiscalclock-ffi
cd bindings/dotnet
dotnet pack src --configuration Release --output packages
```

## Example

A 4-5-4 calendar whose year ends on the Saturday nearest 31 January:

```csharp
using Fiscalclock;

FiscalCalendar cal = new("""
    {"spec_version": 1,
     "year": {"type": "week_based", "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
     "week": {"starts_on": "sunday", "numbering": "contains_start"},
     "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                     "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
     "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
                "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}}}
    """);

Period fy2023 = cal.Period(Level.Year, 2023);
// fy2023.Start is 2023-01-29, fy2023.EndExclusive is 2024-02-04 and fy2023.Weeks is 53.

Location here = cal.Locate(new DateOnly(2024, 2, 3));
string label = cal.Format(here.Quarter); // "Q4 FY2023"
```

## API

`new FiscalCalendar(definition)` takes the definition as JSON text, validates it once, and throws `FiscalclockException` if it is invalid. A calendar never changes, so threads may share one. The garbage collector frees its native memory, so there is nothing to dispose. The operations are specified in [`spec/api-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md).

| Member | Returns |
| --- | --- |
| `Locate(date)` | The `Location` of a date: its year, quarter, period and week. |
| `Period(level, year, index)` | The `Period` with those coordinates. Omit `index` for a year. |
| `Shift(period, n)` | The `Period` `n` steps away at the same level. |
| `Parent(period)` | The enclosing `Period` one level up. |
| `Children(period, level)` | The `Period`s at `level` inside `period`. |
| `Years(first, last)` | The years numbered `first` to `last`, inclusive. |
| `Format(period, scheme)` | The label under `scheme`, or under the default scheme if you omit it. |
| `Parse(label)` | The `Period` that `label` names. |
| `Dimension(start, endExclusive)` | One `DimensionRow` per day. Its `Labels` holds the label columns by name. |
| `DimensionCsv(start, endExclusive)` | The same rows as CSV text. |
| `Overlapping(level, start, endExclusive)` | The `Period`s at `level` that share a day with the range. |
| `ToDate(level, date)` | The `Period` containing a date, and its days up to and including that date. |
| `Trailing(level, date, n)` | The `n` `Period`s ending with the one that contains a date, oldest first. |
| `Check(rows, ends)` | Whether each `CheckRow`'s start and end are those of the period it names, by a label or a `PeriodRef`, and the number of rows with each status. `ends` is `CheckEnds.Inclusive` or `CheckEnds.Exclusive` and has no default. |
| `Explain(date)` | The rules applied to locate a date, step by step. |
| `Describe()` | The whole definition as one paragraph of English, for a person to confirm. |
| `CalendarId`, `CanonicalJson` | The definition's identity and canonical form, computed on each read. |
| `CallJson(op, args)` | The core's JSON text for operation `op` with the JSON text `args`. |

These members are static:

- `Validate(definition)` returns a `ValidationResult` and does not throw for an invalid definition.
- `Infer(yearEnds, quarterEnds)` returns the definitions that fit known period ends. The fields that a candidate lists in `Undetermined` are placeholders for you to decide.
- `ValidateJson(definition)`, `CallJson(definition, op, args)` and `InferJson(args)` return the core's JSON text unchanged. In that text an error is JSON too, not an exception.
- `CoreVersion` is the version of the native library.

Where a `period` is an argument, pass a `Period`, or its coordinates as `new PeriodRef(Level.Quarter, 2023, 4)`. Every period is the half-open interval from `Start` up to, but not including, `EndExclusive`.

## Dates

A date argument is a `DateOnly` or an ISO `YYYY-MM-DD` string. `DateTime` and `DateTimeOffset` do not compile there, because their calendar day depends on a time zone. Convert the value to the zone you mean, then call `DateOnly.FromDateTime`.

## Errors

`FiscalclockException` has the `Code`, `Path`, `Hint` and `Details` of the first error, and `Errors` holds every one, because validation can report several. Match on `Code` and `Path`, not on the wording of messages. `ErrorCode.InvalidDate` is `INVALID_DATE` in the [error catalogue](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md#error-catalogue).

When a label matches more than one period, `Parse` throws `ErrorCode.AmbiguousLabel` with every match in `Details.Candidates`, and never picks one.

## Licence

MIT OR Apache-2.0, at your option.
