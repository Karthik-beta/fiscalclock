# fiscalclock for Go

Go package for [fiscalclock](https://github.com/Karthik-beta/fiscalclock), a fiscal calendar engine. You describe a fiscal calendar as a JSON definition, and the package answers questions about it: which fiscal year, quarter, period and week a date falls in, the bounds of any period, labels such as `Q4 FY2023`, and a day-by-day date dimension.

The package has no built-in calendars. Every calendar is a definition you supply, in the format specified in [`spec/definition-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md).

All computation happens in the fiscalclock Rust core, compiled to WebAssembly and translated to Go by [wasm2go](https://github.com/ncruces/wasm2go). There is no cgo and no dependency, so you need no C compiler and can cross-compile. The Go code only converts values, so results are identical to the other packages. CI compares them byte for byte over the [conformance cases](https://github.com/Karthik-beta/fiscalclock/blob/main/conformance/README.md). The definition format and API are version 1 drafts and may change before 1.0.

## Install

```sh
go get github.com/Karthik-beta/fiscalclock-go
```

It needs Go 1.26 or later. [`fiscalclock-go`](https://github.com/Karthik-beta/fiscalclock-go) holds the released copies; the code is developed in [`bindings/go`](https://github.com/Karthik-beta/fiscalclock/tree/main/bindings/go) of the main repository.

To build it from a clone of the main repository, you also need Rust 1.85 or later with the `wasm32-unknown-unknown` target:

```sh
cargo build --release --locked -p fiscalclock-ffi --target wasm32-unknown-unknown
cd bindings/go
go run github.com/ncruces/wasm2go@v0.5.0 -pkg core -o internal/core/core.go ../../target/wasm32-unknown-unknown/release/fiscalclock.wasm
go test -short .
```

To use that build from another module, add `replace github.com/Karthik-beta/fiscalclock-go => <path to bindings/go>` to that module's `go.mod`.

CI tests it on Linux x86_64 and arm64, macOS arm64 and Windows x86_64.

## Example

A 4-5-4 calendar whose year ends on the Saturday nearest 31 January. [`example_test.go`](example_test.go) is this program with its errors checked.

```go
cal, err := fiscalclock.NewCalendar(`{"spec_version": 1,
 "year": {"type": "week_based", "anchor": {"edge": "end", "month": 1, "day": "last", "rule": "nearest"}},
 "week": {"starts_on": "sunday", "numbering": "contains_start"},
 "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                 "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
 "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
            "templates": {"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}}}}}`)

here, err := cal.Locate("2024-02-03")
label, err := cal.Format(here.Quarter.PeriodRef) // "Q4 FY2023"
```

## API

`NewCalendar(definition)` validates a definition once. Goroutines may share a calendar. It runs one call at a time, so make one for each goroutine if calls must run in parallel. Each holds more than 1 MiB of ordinary Go memory, and there is nothing to close. That memory grows with the largest result and never shrinks, so after a large `Dimension` call, drop the calendar to free it. The operations are specified in [`spec/api-v1.md`](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md).

| Method of `Calendar` | Returns |
| --- | --- |
| `Locate(date)` | The `Location` of a date: its year, quarter, period and week. |
| `Period(ref)` | The `Period` with those coordinates. |
| `Shift(ref, n)` | The `Period` `n` steps away at the same level. |
| `Parent(ref)` | The enclosing `Period` one level up. |
| `Children(ref, level)` | The `Period`s at `level` inside a period. |
| `Years(first, last)` | The years numbered `first` to `last`, inclusive. |
| `Format(ref)`, `FormatScheme(ref, scheme)` | The label under the default or a named scheme. |
| `Parse(label)` | The `Period` that `label` names. |
| `Dimension(start, endExclusive)` | One `DimensionRow` per day. Its `Labels` holds the label columns by name. |
| `DimensionCSV(start, endExclusive)` | The same rows as CSV text. |
| `Overlapping(level, start, endExclusive)` | The `Period`s at `level` that share a day with the range. |
| `ToDate(level, date)` | The `Period` containing a date, and its days up to and including that date. |
| `Trailing(level, date, n)` | The `n` `Period`s ending with the one that contains a date, oldest first. |
| `Check(rows, ends)` | A `CheckResult`: whether the `Start` and `End` of each `CheckRow` are those of the period that its `Label` or `PeriodRef` names. `ends` is `EndsInclusive` or `EndsExclusive` and has no default. |
| `Explain(date)` | The rules applied to locate a date, step by step. |
| `Describe()` | The whole definition as one paragraph of English, for a person to confirm. |
| `ID()`, `CanonicalJSON()` | The definition's identity and canonical form. |
| `CallJSON(op, args)` | The core's JSON text for operation `op` with the JSON text `args`. |

The package also has the functions `Validate(definition)` and `Infer(yearEnds, quarterEnds)`, and `ValidateJSON`, `CallJSON` and `InferJSON`, which return the core's JSON text unchanged. In that text an error is JSON too.

A `ref` is a `PeriodRef`, such as `fiscalclock.PeriodRef{Level: fiscalclock.LevelQuarter, Year: 2023, Index: 4}`. A year has no `Index`. A `Period` holds its own as `p.PeriodRef`. Every period is the half-open interval from `Start` up to, but not including, `EndExclusive`.

## Dates

A date is a `fiscalclock.Date`, a string type that holds `YYYY-MM-DD`. A `time.Time` does not compile there, because its calendar day depends on a time zone. Choose the zone, then format the value: `fiscalclock.Date(t.In(zone).Format(time.DateOnly))`.

## Errors

Every error is a `fiscalclock.Errors` with one or more `*fiscalclock.Error`, because validation can report several. `errors.As` finds the first:

```go
var problem *fiscalclock.Error
if errors.As(err, &problem) && problem.Code == fiscalclock.CodeAmbiguousLabel {
    // problem.Details.Candidates holds every match
}
```

Match on `Code` and `Path`, not on the wording of messages. `CodeInvalidDate` is `INVALID_DATE` in the [error catalogue](https://github.com/Karthik-beta/fiscalclock/blob/main/spec/api-v1.md#error-catalogue). When a label matches more than one period, `Parse` returns `CodeAmbiguousLabel` with every match, and never picks one.

If the core panics or runs out of memory, the call returns `CodeInternal`, and so does every later call on that calendar. Other calendars keep working.

## Licence

MIT OR Apache-2.0, at your option.
