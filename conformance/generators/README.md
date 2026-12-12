# Vector generators

These scripts write every file under `conformance/vectors/`. All but `pandas_vectors.py` use the Python standard library only, read no network or clock, and never import fiscalclock. The expected results come from `fiscal_oracle.py`, a separate implementation of `spec/definition-v1.md` and `spec/api-v1.md` built on Python `datetime`. ISO week vectors come from `date.isocalendar()` instead.

## Run

```sh
python -I conformance/generators/generate.py   # rewrite all vectors
python -I conformance/generators/check.py      # CI: regenerate into a temp dir, diff, validate the schema
```

`generate.py` is deterministic, so two runs give identical bytes. It deletes any `*.json` file in a vector group that it did not produce. `check.py` exits 1 when a committed file is missing, extra or different, or when a file fails `conformance/schema/vector.schema.json`. It ignores CRLF versus LF differences. Each script takes about 15 seconds, most of it spent checking year numbering over every fiscal year in the supported range.

## Files

- `fiscal_oracle.py` is the independent model. It covers year bounds, structure, `locate`, `shift`, `parent`, `children`, `years`, `format`, `parse`, `dimension`, `dimension_csv`, the canonical form with `calendar_id`, and the computed validation checks: `YEAR_NUMBER_COLLISION` and `MAJORITY_TIE` over every fiscal year in the supported range, and the cross-block checks on `exceptions.history` (`EXCEPTIONS_OVERLAP`, `CHANGE_NOT_ON_BOUNDARY`, and `SUBDIVISION_YEAR_MISMATCH`, `QUARTERS_SUM_MISMATCH` and `WEEKS_SUM_MISMATCH` for transitions), and the cross-block checks of a `table` subdivision against its `year` block (`SUBDIVISION_YEAR_MISMATCH` at `subdivision.boundaries[0]`, `subdivision.boundaries[n]` and `subdivision.boundaries`, and `QUARTERS_SUM_MISMATCH` at `subdivision.quarters`). It does not model the other validation codes; their vectors take code and path from the spec text. Dates are proleptic ordinals, so boundary arithmetic works past 0001-01-01 and 9999-12-31.
  - A calendar is a list of regimes: the top-level `year` and `subdivision`, then one per `exceptions.history` entry. `Calendar.seq` lists every fiscal year in the supported range in date order (each regime's years, with each entry's transition between them), and every operation works on positions in that list. A definition without `exceptions` has one regime and gives the same results as before 0.2.0; `check.py` proves it by regenerating every older vector byte for byte.
  - Table years and the `table` subdivision (fiscalclock 0.3.0, ADR-0022) are modelled from the 0.3.0 spec text. A rule whose subdivision is a `table` produces only the fiscal years between the table's first and last entry, so `Calendar.seq` narrows that regime to them: regime 0 with a table starts the calendar at its first entry, and a last regime with a table ends it at its last entry. Period *k* of such a year is the *k*-th listed period starting on or after the year's first day. Weeks count from the year's first day, `weeks` is null, a week's parent is the year and weeks do not nest in quarters or periods. For the history checks, a year start under a rule with a table must lie inside its table, and for the change point under the previous rule the day after the table's last year also counts. `has_extra_week` is false for every year of a `table` subdivision, because only a `week_pattern` subdivision names an extra week; the vectors avoid 371-day years in a `table` subdivision, since the spec does not say this in so many words.
- `vectorlib.py` holds the definition builders, the case runner and the writer.
- `oracle_vectors.py` writes `vectors/oracle/`:
  - `week-based-<edge>-<rule>-<weekday>` holds 42 week-based definitions, one for each edge, rule and week-start weekday, with rotating anchor months and period patterns. Each has year bounds for 2015 to 2030 and full locations on boundary days. Each is named by its edge year when that passes validation, otherwise by the other edge, otherwise by `majority`. Two combinations, start/nearest/saturday and start/nearest/sunday, collide under both `start` and `end` and use `majority`; their descriptions say so.
  - `nrf-4-5-4` covers NRF years 2016 to 2030, the structure of 2017, 2023 and 2024, all weeks of 2023, navigation across 53-week years, and labels, including `FY2023 Q01`, which is not recognised because `{q}` has no leading zero.
  - `apple-style` uses an illustrative 4-4-5 pattern with the extra week in period 1, plus two-digit labels with `century_pivot`.
  - `iso-week-year` uses `year_number: "majority"`. It locates 28 December and 4 January for every year 1600 to 2399, and 1 January and 31 December for 1970 to 2069, and formats and parses week and year labels for 2015 to 2030. The expected values, year numbers included, come from `date.isocalendar()` and `date.fromisocalendar()`.
  - The `fixed-*` files cover 1 January, 1 April (India FY and AY, and a `{yy}-{yy_next}` scheme with `century_pivot`), 1 July, 1 October (US federal), 6 April (UK tax year), and day 30 or 31 starts under `clamp` and `next`.
  - `dimension-nrf` has JSON rows and the exact CSV text, and an empty range as `[]` and as the CSV header row alone.
  - `dimension-columns-april-march` and `dimension-columns-apple` cover the columns added in 0.4 (ADR-0042) across year and quarter boundaries: quarters and years that start mid-week, a 53-week year and running numbers counted from the first supported fiscal year. The oracle counts week starts day by day and the earlier years' quarters, periods and weeks one year at a time.
  - `labels-ambiguous-india` has an `AMBIGUOUS_LABEL` case with its candidates and `LABEL_NOT_RECOGNISED` cases.
  - `labels-range-before-checks` shows that `parse` checks the range before the two-digit year checks: labels whose only match names a year outside the range are `OUT_OF_RANGE` even when `{yy_next}` or `{yy}` disagrees (`0000-05`, `99-05` with `century_pivot` 9999, `0000/01`), and an in-range `{yyyy}/{yy}` label whose `{yy}` disagrees is `LABEL_NOT_RECOGNISED`.
  - `calendar-id-pair-a` and `calendar-id-pair-b` must share one `calendar_id`.
  - `canonical-non-ascii` has Japanese templates written as raw UTF-8 and a template with a tab, U+001F, a quote and a backslash. Its canonical string is typed by hand in the generator, which asserts that the oracle agrees.
  - `range-edges-*` covers the first and last supported fiscal years.
- `history_vectors.py` adds the `history-*` files to `vectors/oracle/`, for calendars whose year rule changes (`exceptions.history`, fiscalclock 0.2.0). Their definitions are shaped like the changes in [`research/filers/`](../../research/filers/README.md), with illustrative quarter splits, weeks and labels:
  - `history-jul-to-apr-9-month-transition`, `history-oct-to-apr-18-month-transition-{start,end,majority}` and `history-jan-to-apr-15-month-transition` change between fixed-date rules through a `calendar_months` transition of 9, 18 and 15 months. The 18-month files number the years by `start` and `end`, which skip 2025 at the change, and by `majority`, which does not; they cover `PERIOD_NOT_FOUND` at `year` for the skipped number, empty `years`, and labels that name it.
  - `history-quarters-change-no-transition` changes the quarter pattern on a date that is a year boundary of both rules, with no transition.
  - `history-week-based-to-week-based-week-pattern-transition`, `history-fixed-to-week-based-no-transition`, `history-fixed-to-week-based-week-pattern-transition` and `history-week-based-to-fixed-calendar-months-transition` change between year types.
  - `history-two-entries` and `history-three-entries` have two and three history entries.
  - `history-yy-end-with-offset` uses `{yy_end}` in a scheme with `offset` 1 (the transition is "FY 2025-26").
  - `history-parse-out-of-range` and `history-parse-skipped-and-out-of-range` cover `parse` of labels that name numbers outside the supported range (`OUT_OF_RANGE` at `label` only when no matching template names a number inside it; a skipped number is inside).
  - `history-range-*` cover the edges of the supported range: a transition as the first or the last supported fiscal year, a regime 0 with no supported year, and `from` on 0002-01-01 and 9998-12-31.
  - `history-calendar-id-pair-a` and `-b` must share one `calendar_id`; the canonical string is typed by hand in `CANONICAL_HISTORY`. `history-exceptions-null` has `"exceptions": null` and the same `calendar_id` as `calendar-id-pair-a`.
- `table_vectors.py` adds the `table-*` files to `vectors/oracle/`, for table years and the `table` subdivision (fiscalclock 0.3.0). Every date in them is illustrative, and each description says so:
  - `table-year-table-subdivision` is shaped like the Nepal example of ADR-0022: year starts 2024-07-16, 2025-07-17 and 2026-07-17 (unverified, from the research proposal), numbered 2081 to 2083 by `start` with `offset` 57, and twelve invented periods per year.
  - `table-fixed-date-erp-13-periods` and `table-week-based` put a `table` subdivision inside a `fixed_date` year (thirteen periods per year, as an ERP import might list them) and a `week_based` year (twelve periods that ignore week boundaries).
  - These three cover every operation: `validate`, `years`, `period`, `locate`, `shift` across years and off either end of the table, `parent`, `children` (including `LEVEL_NOT_NESTED`), `format`, `parse`, and `dimension` and `dimension_csv` over a year boundary and over each edge of the table. Dates, numbers and labels outside the table are `OUT_OF_RANGE`.
  - `table-history-table-then-rule` has a table year as regime 0, then a `week_pattern` transition that starts on the day after the table's last year; `table-history-rule-then-table` has a last regime with a table, which ends the calendar.
  - `table-week-based-narrowed-numbering` shows that year numbering runs only over the years a table covers: ISO week years numbered by `start` collide over the whole range but not over 2016 to 2018.
  - `table-calendar-id-pair-a` and `-b` must share one `calendar_id`.
  - The oracle does not model `explain`, so no vector covers it.
- `range_vectors.py` adds the `range-operations-*` files to `vectors/oracle/`, for `overlapping`, `to_date` and `trailing` (fiscalclock 0.4.0, ADR-0043). The oracle selects spans by date for `overlapping` and walks back through each fiscal year's spans for `trailing`, without its own `shift`; special periods hold no days and are never returned.
  - `range-operations-nrf` covers every level around the 53-week NRF year 2023, an empty range, and the argument errors: `n` of 0, 10,001, -1, a string and 1.5 (`INVALID_ARGUMENT` at `n`), an unknown level, a reversed range and one of 146,098 days (`INVALID_ARGUMENT` at `end_exclusive`), and invalid dates.
  - `range-operations-special-periods` and `range-operations-history` cover the illustrative calendars of `special_vectors.py` and `history_vectors.py`: periods before a year with special periods, and quarters across a nine-month transition.
  - `range-operations-range-edges` covers the first and last supported fiscal years: `OUT_OF_RANGE` at `n` when `trailing` needs an earlier year (also for `n` = 10,000), and at `start` or `end_exclusive` for `overlapping`.
- `docs_example_vectors.py` adds `docs-example-april-march`, `docs-example-4-4-5` and `docs-example-retail-4-5-4` to `vectors/oracle/`: each example definition in `docs/examples/` unchanged, with its fiscal years 2015 to 2035. The website's build checks its downloadable calendar tables against these year bounds, so `check.py` fails when an example changes until the vectors are regenerated.
- `error_vectors.py` writes `vectors/errors/`. The `definition-*` files hold one invalid definition per validation code, and the expected code and path come from reading the spec. The `definition-year-number-collision-*` and `definition-majority-tie-*` files are computed by the oracle's scan of the supported range. [Year numbers must be unique](../../spec/definition-v1.md#year-numbers-must-be-unique) defines which years `details.years` lists, and the oracle computes them by that rule. The files added for 0.2.0 (`definition-year-number-collision-across-change`, `definition-majority-tie-transition` and `definition-majority-tie-three-calendar-years`) assert `details`; the four files from 0.1.0, written when the spec did not yet say which years, assert code and path only. The `runtime-*` files cover runtime errors computed by the oracle, with paths from the api-v1.md table "Paths for common errors". The 0.2.0 files for `exceptions` take code and path from the spec's `exceptions` section; for the cross-block checks and year numbering across a change, the generator also asserts that the oracle computes the same errors in the same order. They write `expect_error` as a list, which the runners compare with the whole sorted error list, so a definition that also produced another error would fail; a single object is compared with the first error only. The 0.3.0 files for tables (`definition-table-*`, `definition-history-table-*`, `definition-year-number-table` and `definition-history-year-table-calendar-months`) follow the same pattern: block-level codes and paths come from the spec's `table` sections, and for the cross-block checks and year numbering the generator asserts that the oracle computes the same list. `definition-year-number-table` replaces `definition-unsupported-feature-year-number-table` (`year_number: "table"` is now `INVALID_VALUE`), and `definition-history-year-table-calendar-months` replaces `definition-history-year-reserved` (a table year in a history entry is no longer reserved); issue #85 explains both changes.
- `spec_cited_vectors.py` writes `vectors/spec/` and `vectors/cited/`. Their expected values are typed in from the spec or from a quoted source, and the generator stops if the oracle disagrees.
- `pandas_vectors.py` writes `vectors/pandas/` (see [pandas FY5253 vectors](#pandas-fy5253-vectors)).
- `schema_check.py` is a small validator for the JSON Schema keywords the vector schema uses. It rejects any keyword it does not implement.

## pandas FY5253 vectors

`pandas_vectors.py` gives the week-based year bounds a second source that shares no code with `fiscal_oracle.py`. It takes every year-end date from the `FY5253` offset of pandas 3.0.6 (released 17 September 2026, per [PyPI](https://pypi.org/project/pandas/3.0.6/)), and derives the other fields by date arithmetic on those dates. It does not import fiscalclock or `fiscal_oracle.py`. pandas is a dependency of this script only; `generate.py` and `check.py` stay standard library only, and they neither write nor delete `vectors/pandas/`, because `vectorlib.write_all` touches only the groups in `GROUPS`. The script refuses to run under any other pandas version.

```sh
uv run --no-project --with pandas==3.0.6 python -I conformance/generators/pandas_vectors.py           # rewrite vectors/pandas/
uv run --no-project --with pandas==3.0.6 python -I conformance/generators/pandas_vectors.py --check   # CI: regenerate into a temp dir, diff, validate the schema
```

### Mapping from FY5253 to a definition

The [pandas documentation for `FY5253`](https://pandas.pydata.org/docs/reference/api/pandas.tseries.offsets.FY5253.html) (as of 1 November 2026) describes `weekday` as an integer from 0 (Monday) to 6 (Sunday), `startingMonth` as the month in which the fiscal year ends, and `variation` as `"nearest"` (the year ends on the weekday closest to the last day of that month) or `"last"` (the year ends on the final such weekday of that month). Each `FY5253(weekday=w, startingMonth=m, variation=v)` maps to:

| FY5253 | Definition | Reason |
| --- | --- | --- |
| `startingMonth=m` | `year.anchor.edge: "end"`, `month: m`, `day: "last"` | pandas fixes the year's last day relative to the last day of month `m`. |
| `variation="last"` | `rule: "last"` | The final weekday `w` of the month is the latest `w` on or before its last day, which is the spec's `last` rule. |
| `variation="nearest"` | `rule: "nearest"` | Both pick the weekday closest to the target; a weekday is never four days from the target both ways, so neither needs a tie rule. |
| `weekday=w` | `week.starts_on`: the weekday after `w` | The spec has no year-end weekday; with edge `end` the year's last day is the day before `week.starts_on` (definition-v1.md, "Week-based year"). |

The subdivision is an arbitrary valid 4-4-5 pattern with the extra week in period 12. No case asserts quarters, periods or weeks, because pandas does not model them.

### Coverage and year numbers

The script writes one file, `fy5253-<variation>-<weekday>-m<month>`, for each of the 168 combinations of 7 weekdays, 12 months and 2 variations. Each file has a `validate` case that asserts only `ok: true`, `period` cases with the exact year for the fiscal years numbered 2000 to 2030, and `locate` cases that assert the date and the containing year on each year's last day and the next year's first day for 2024 to 2026.

The spec rejects a scheme that gives two fiscal years one number or skips a number (`YEAR_NUMBER_COLLISION`) or a `majority` tie (`MAJORITY_TIE`) anywhere in the supported range. The script picks `year_number: "end"` when it numbers consecutively every FY5253 year whose last day falls in 1700 to 2099, and `"majority"` otherwise. Those 400 years are 146,097 days, a whole number of weeks, which the script asserts, so the pattern of year ends repeats in every 400-year cycle and one cycle stands for the whole range. The result is `"majority"` for the seven December `nearest` combinations, whose year can end on 1 to 3 January, and `"end"` for the other 161.

## Reading conventions used by the vectors

- `expect_subset` applies recursively. A nested object lists only the keys it asserts.
- `expect_error` may carry `details`, and when present it is compared exactly. The `AMBIGUOUS_LABEL` candidates use it.
