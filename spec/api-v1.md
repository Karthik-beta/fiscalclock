# Operations and outputs, API version 1

Status: draft for fiscalclock 0.2.0. Last reviewed: 15 Nov 2026.

Every operation is defined once, in the Rust core, as JSON in and JSON out. The Rust crate, the Python package and the npm package expose these operations with native types at the edge, and each also returns the core's JSON unchanged, so the same definition and inputs give byte-identical JSON in every language.

## Conventions

- Dates are civil dates in ISO 8601 extended format, `YYYY-MM-DD`, proleptic Gregorian, years 0001–9999. Anything else, including a time or zone suffix, is `INVALID_DATE`.
- Every period is the half-open interval `[start, end_exclusive)`. `last_day` is `end_exclusive` minus one day.
- Levels are `"year"`, `"quarter"`, `"period"` and `"week"`.
- No operation reads the clock, the environment or any global state. "Current" questions take the date as an argument.
- JSON output has keys in the order shown in this document, no insignificant whitespace, and integers in plain decimal. Output contains no floating-point numbers in API version 1.

## Values

### Period

```json
{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true}
```

| Key | Meaning |
| --- | --- |
| `level` | The period's level. |
| `year` | Fiscal year number under the default naming scheme, including its `offset`. |
| `index` | 1-based position within the fiscal year; `null` for a year. |
| `start`, `end_exclusive`, `last_day` | Bounds. |
| `days` | Number of days. |
| `weeks` | Number of weeks, the period's `days` divided by 7, when the subdivision of the period's fiscal year is `week_pattern` or `anchored` in a `week_based` year, or a `week_pattern` transition; `null` otherwise, including for a `table` subdivision and for every period of a stub year, whose first and last periods are not whole weeks. |
| `has_extra_week` | For a year, quarter or period: true when it contains the extra week. For a week: true when it is the extra week. Only a 371-day year of a `week_based` regime whose subdivision is `week_pattern` has an extra week (a `table` or `anchored` subdivision has none), so this is always false in `fixed_date` years and in every period of a transition. |

### Location

Returned by `locate`.

```json
{"date":"2024-02-03","year":{…},"quarter":{…},"period":{…},"week":{…},"day_of_year":371,"day_of_quarter":98,"day_of_period":35,"day_of_week":7}
```

`day_of_*` values are 1-based. `day_of_week` counts from `week.starts_on` (1) to the day before it (7).

### Error

```json
{"code":"WEEKS_SUM_MISMATCH","path":"subdivision.periods","message":"periods sum to 51 weeks, expected 52","hint":"add one week to a period","details":null}
```

- `code` is stable and listed in the [error catalogue](#error-catalogue). Code and path must match across languages; `message` and `hint` are produced by the core and are therefore also identical, but tests must not depend on their wording.
- `path` is the JSON path of the offending field in dotted form with `[i]` for array indexes, such as `naming.schemes.fy.templates.year` or `subdivision.periods[3]`. An empty string means the whole input. For operation arguments, `path` names the argument, such as `date`.
- `details` is `null` or an object. `AMBIGUOUS_LABEL` puts its candidates here as `{"candidates":[…]}` (see [`parse`](#parse)). `YEAR_NUMBER_COLLISION` and `MAJORITY_TIE` put the affected years here as `{"years":[…]}`, as described in [Year numbers must be unique](definition-v1.md#year-numbers-must-be-unique). `RULE_CONFLICT` puts every conflicting fiscal year here as `{"years":[{"start":"…","end_exclusive":"…","subdivision_end_exclusive":"…"},…]}`, as described in [Cross-block checks](definition-v1.md#cross-block-checks). Every other code has `details: null`.

Paths for common errors:

| Error | Path |
| --- | --- |
| `SHORT_MONTH_POLICY_MISSING` | `year.short_month` |
| `EXTRA_WEEK_MISSING` | `subdivision.extra_week` |
| `UNSUPPORTED_COMBINATION` | `subdivision.type` |
| `CENTURY_PIVOT_MISSING` | `naming.schemes.<name>.century_pivot` |
| `YEAR_NUMBER_COLLISION`, `MAJORITY_TIE` | `naming.schemes.<name>.year_number` |
| `INVALID_JSON` | `""` (empty string) |
| Any error in a history entry's `year` or `subdivision` block | The top-level path prefixed with `exceptions.history[i].`, such as `exceptions.history[0].year.short_month` |
| `EXCEPTIONS_OVERLAP`, and `CHANGE_NOT_ON_BOUNDARY` for the previous regime's rule | `exceptions.history[i].transition.start` when entry *i* has a transition, otherwise `exceptions.history[i].from` |
| `CHANGE_NOT_ON_BOUNDARY` for the entry's own rule | `exceptions.history[i].from` |
| `INVALID_VALUE` when `transition.start` is on or after `from` | `exceptions.history[i].transition.start` |
| `SUBDIVISION_YEAR_MISMATCH` for a `calendar_months` transition | `exceptions.history[i].transition.subdivision.month_start_day` |
| `SUBDIVISION_YEAR_MISMATCH` for a `week_pattern` transition | `exceptions.history[i].transition.subdivision.type` |
| `QUARTERS_SUM_MISMATCH` for a transition | `exceptions.history[i].transition.subdivision.quarters` |
| `WEEKS_SUM_MISMATCH` for a transition | `exceptions.history[i].transition.subdivision.periods` |
| `STUB_WITHOUT_FIXED_YEAR`, `STUB_OUT_OF_BOUNDS` | `subdivision.stub` |
| `RULE_CONFLICT` | `subdivision.anchor` |
| `UNSUPPORTED_COMBINATION` for `extra_week` in a stub year | `subdivision.extra_week` |
| An invalid scheme name | `naming.schemes.<name>` |
| `PERIOD_NOT_FOUND` from `period` for an index the fiscal year does not have | `index` (`OUT_OF_RANGE` from `period` is at `year`) |
| `PERIOD_NOT_FOUND` from `period` for a year number between the first and last supported numbers that no fiscal year has (a number skipped at a change of rule) | `year` |
| Any error about a `period` argument, including `PERIOD_NOT_FOUND` from `shift` and `INVALID_ARGUMENT` from `parent` for a year | `period` |
| `OUT_OF_RANGE` from `shift` | `n` |
| `TEMPLATE_MISSING`, `ERA_NOT_DEFINED`, and `OUT_OF_RANGE` from `format` | `period` |
| `SCHEME_NOT_FOUND` from `format` | `scheme` |
| `LABEL_NOT_RECOGNISED` and `AMBIGUOUS_LABEL` from `parse` | `label` |
| `OUT_OF_RANGE` from `locate` and `explain` | `date` |
| `OUT_OF_RANGE` from `dimension` | `start` if its fiscal year is out of range, otherwise `end_exclusive` when the fiscal year of the range's last day (`end_exclusive` minus one day) is out of range. An empty range returns `[]` without this check. |
| `INVALID_ARGUMENT` from `dimension` (`start` after `end_exclusive`, more than 146,097 days, or more than 128 MiB of label text) | `end_exclusive` |
| `INVALID_ARGUMENT` and `OUT_OF_RANGE` from `overlapping` | As for `dimension`, after `level` is checked |
| `OUT_OF_RANGE` from `to_date` and `trailing` for a date whose fiscal year is outside the supported range | `date` |
| `INVALID_ARGUMENT` from `trailing` for an `n` that is not an integer from 1 to 10,000 | `n` (checked before `date` is located) |
| `OUT_OF_RANGE` from `trailing` when its first period would be before the first supported fiscal year | `n` |
| `INVALID_ARGUMENT` from `check` for `ends` that is neither `"inclusive"` nor `"exclusive"`, and for `rows` that is not an array, has more than 10,000 rows, or has ambiguous rows with more than 100,000 candidates in all | `ends` or `rows` |
| `INVALID_ARGUMENT` and `INVALID_DATE` from `check` for one row | The row or its key, such as `rows[3]` or `rows[3].start` |
| `LEVEL_NOT_NESTED` and an invalid `level` from `children`, and an invalid `level` from `overlapping`, `to_date` and `trailing` | `level` |
| `INVALID_ARGUMENT` from `years` (`from` after `to`, or more than 10,000 years) | `to` |
| `OUT_OF_RANGE` from `years` | `from` if that fiscal year is out of range, otherwise `to`. A number is out of range when it is below the first or above the last supported year number; a skipped number between them is not. |
| `PERIOD_NOT_FOUND` from `period` for a negative index or one too large to represent | `index` |
| `INVALID_ARGUMENT` from `period` when an `index` is given for a year, or none is given for a quarter, period or week | `index` |
| `OUT_OF_RANGE` for a `year` argument that is an integer too large for 32 bits | `year` |
| `OUT_OF_RANGE` from `parse` when at least one template match is out of range and none is in range (see [`parse`](#parse)) | `label` |
| `INVALID_DATE` | The date argument: `date`, `start` or `end_exclusive` |
| `INVALID_ARGUMENT` from `infer` for a list that is not an array or has more than 400 dates, and for no `year_ends` | `year_ends` or `quarter_ends` |
| `INVALID_DATE` and `INVALID_ARGUMENT` from `infer` for one date of a list | The entry, such as `year_ends[1]` |
| `INVALID_ARGUMENT` for a missing argument, or one of the wrong JSON type | The argument's name |
| `INVALID_ARGUMENT` for an unknown operation name | `op` |
| `INVALID_ARGUMENT` when the arguments are not a JSON object, or repeat a key | `""` (empty string) |
| `INVALID_ARGUMENT` at the C ABI boundary for a NULL input pointer or invalid UTF-8 | `""` (empty string) |

When validation finds a `MAJORITY_TIE` in a scheme, it does not also report `YEAR_NUMBER_COLLISION` for that scheme.

A failed operation returns `{"errors":[Error, …]}`. Validation reports every error it finds, sorted by the UTF-8 bytes of `path`, then by `code`; errors with the same path and code keep the order in which validation found them. For example, when a history entry without a transition has a `from` that fails both `CHANGE_NOT_ON_BOUNDARY` checks, the previous regime's error comes first (see [Cross-block checks](definition-v1.md#cross-block-checks)). Other operations report one error.

## Operations

| Operation | Arguments | Result |
| --- | --- | --- |
| `validate` | `definition` | `{"ok":true,"calendar_id":"…","canonical":"…"}` or errors. `FiscalCalendar::call_json("validate", args)` runs on a definition that is already valid, so it returns the `ok` result and ignores `args` once they parse as a JSON object. |
| `locate` | `date` | Location |
| `period` | `level`, `year`, `index` (omit or `null` for a year) | Period, or `PERIOD_NOT_FOUND` |
| `shift` | `period`, `n` (integer) | The period `n` steps away at the same level, crossing years as needed. Special periods are skipped, and shifting a special period is `INVALID_ARGUMENT` at `period` ([Special periods](#special-periods)). |
| `parent` | `period` | The enclosing period one level up: week → period when the subdivision of the week's fiscal year is `week_pattern` (a `week_based` year or a `week_pattern` transition), week → year otherwise (a `calendar_months` or `table` subdivision, or a `calendar_months` transition), period → quarter, quarter → year. A year has no parent (`INVALID_ARGUMENT`). |
| `children` | `period`, `level` | Periods at `level` inside `period`, in order. `week` children of a quarter or period are `LEVEL_NOT_NESTED` unless the subdivision of its fiscal year is `week_pattern`, because weeks cross period boundaries in a `calendar_months` or `table` subdivision and in a `calendar_months` transition. |
| `years` | `from`, `to` (fiscal year numbers, inclusive, `from` ≤ `to`, at most 10,000 years: `to` − `from` + 1 ≤ 10,000) | Array of the year Periods whose numbers lie in [`from`, `to`], in order. It is empty only when every number in the range is skipped at a change of rule. |
| `format` | `period`, `scheme` (optional) | `{"label":"…","scheme":"…"}`, or `TEMPLATE_MISSING` when the scheme has no template for the level, or `ERA_NOT_DEFINED` when no era labels the year, or `SCHEME_NOT_FOUND` |
| `parse` | `label` | Period, or `AMBIGUOUS_LABEL`, or `LABEL_NOT_RECOGNISED` |
| `dimension` | `start`, `end_exclusive` (`start` ≤ `end_exclusive`, at most 146,097 days, which is 400 years) | Array of rows, see below; an empty range gives `[]`. The label columns hold at most 134,217,728 bytes (128 MiB) of UTF-8 text: the column's name plus its label (nothing for `null`), added up over every label column and every day. A range with more is `INVALID_ARGUMENT`, checked after `OUT_OF_RANGE` ([ADR-0045](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0045-limits-on-label-text)) |
| `dimension_csv` | `start`, `end_exclusive` | The same rows as CSV text |
| `overlapping` | `level`, `start`, `end_exclusive` (`start` ≤ `end_exclusive`, at most 146,097 days) | Array of the Periods at `level` whose `[start, end_exclusive)` shares at least one day with the range, in order. An empty range gives `[]`. Special periods hold no days, so they are never included. |
| `to_date` | `level`, `date` | `{"period":Period,"start":"…","end_exclusive":"…","days":n}`: the Period at `level` containing `date`, its `start`, the day after `date`, and the number of days from `start` up to and including `date`. |
| `trailing` | `level`, `date`, `n` (integer, 1 ≤ `n` ≤ 10,000) | Array of `n` Periods at `level`, oldest first. The last contains `date`, and each is the `shift` by 1 of the one before, so special periods are skipped. |
| `check` | `ends`, `rows` (at most 10,000) | `{"rows":[…],"counts":{…}}`: for each row of a dataset, whether its bounds are those of the period it names. See [`check`](#check). |
| `explain` | `date` | `{"date":"…","calendar_id":"…","steps":[{"level":"…","rule":"…","result":"…"},…]}`. The `rule` and `result` strings are English for people to read. Their wording is not part of the API and may change in any release. |
| `describe` | none | `{"calendar_id":"…","description":"…"}`. `description` is one paragraph of English that states the whole definition, so that a person can confirm it. As for `explain`, its wording is not part of the API ([ADR-0047](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0047-describe-and-infer)). |

[`infer`](#infer) takes no calendar, so it is not one of these operations: it is a function of its own, `fiscalclock::json::infer(args)` in Rust.

Argument keys that an operation does not use are ignored, so a binding may pass a whole Period where coordinates are expected.

A `period` argument is a Period value or its coordinates `{"level","year","index"}`. The core recomputes the period from its coordinates and ignores any other keys, so a stale or edited Period cannot produce wrong bounds.

### `period`

`period(level, year, index)` reads its arguments in the order `level`, `year`, `index`. A missing argument, or one of the wrong JSON type, is `INVALID_ARGUMENT` at its name; a `year` integer too large for 32 bits is `OUT_OF_RANGE` at `year`; and a negative `index`, or one too large to represent, is `PERIOD_NOT_FOUND` at `index` for a quarter, period or week (for a year, any `index` is `INVALID_ARGUMENT` at `index`, as below). With arguments that can be read, the checks run in this order, and the first that fails gives the error:

1. `year` is below the first or above the last supported year number: `OUT_OF_RANGE` at `year`.
2. `year` is a number skipped at a change of rule: `PERIOD_NOT_FOUND` at `year`.
3. An `index` is given for a year, or none is given for a quarter, period or week: `INVALID_ARGUMENT` at `index`.
4. The fiscal year has no quarter, period or week with that `index`: `PERIOD_NOT_FOUND` at `index`.

### Special periods

A definition with `subdivision.special_periods` *s* ([`definition-v1.md`](definition-v1.md#special-periods), [ADR-0034](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0034-special-periods)) gives each fiscal year of that rule *s* special periods after its *n* regular periods. Special period *j* is the period with index *n* + *j*:

- Its `start` and `end_exclusive` are both the fiscal year's `end_exclusive`, so `days` is 0, `last_day` is the day before `start`, `weeks` is 0 where `weeks` is set and `null` otherwise, and `has_extra_week` is false.
- `period("period", year, n + j)` returns it, and `PERIOD_NOT_FOUND` starts after index *n* + *s*.
- `children` of the year, and of the last quarter, at the `period` level lists it after period *n*; its own `children` at the `week` level are empty. Its `parent` is the last quarter.
- `locate` and `explain` never return it, because it holds no date, and `dimension` has no row for it.
- `format` labels it with the scheme's `period` template, and `parse` finds it the same way.
- `shift` counts regular periods only: shifting period *n* by 1 gives period 1 of the next fiscal year. Shifting a special period, by any `n`, is `INVALID_ARGUMENT` at `period`.

`parse` treats two matches as the same candidate when they have the same level, `start` and `index`, so two special periods of one year stay distinct.

### Calendars whose rule changes

A definition with `exceptions` has a sequence of fiscal years in which the year rule changes, possibly through a transition year ([Timeline](definition-v1.md#timeline)). Every output keeps the shape described in this document. Every definition that fiscalclock 0.1.0 accepts keeps its meaning, canonical form and `calendar_id`. Every successful output is byte-identical to 0.1.0's, except `dimension` and `dimension_csv`, which gain the columns that 0.4 adds ([ADR-0042](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0042-dimension-columns-for-0-4)); the values of their earlier columns are unchanged. Definitions that 0.1.0 rejected may now be valid (`exceptions`, `{yy_end}`), and some messages and hints changed (reserved features now name 0.3).

- Each fiscal year has its own subdivision: a regime's year uses its regime's `subdivision`, and a transition uses its transition's `subdivision`. The number of quarters, periods and weeks, and so the valid indexes, can differ from one fiscal year to the next. Weeks follow the single rule in [`week`](definition-v1.md#week) in every fiscal year.
- `shift` steps through the sequence of fiscal years, and through each fiscal year's own quarters, periods or weeks. `shift` of a year by `n` moves `n` fiscal years along the sequence, not by `n` in the year number. A result outside the supported range is `OUT_OF_RANGE` at `n`, as for any calendar.
- `period` with a `year` between the first and last supported year numbers that no fiscal year has, because the number is skipped at a change of rule, is `PERIOD_NOT_FOUND` at `year`. A `year` below the first or above the last supported number is `OUT_OF_RANGE` at `year`, as for any calendar. [`period`](#period-1) gives the order of these checks. A `period` argument to another operation whose coordinates name a skipped number is `PERIOD_NOT_FOUND` at `period`.
- `years(from, to)` returns every fiscal year whose number lies in [`from`, `to`], in order, and can be empty only when every number in the range is skipped. The bounds for `OUT_OF_RANGE` are the first and last supported year numbers, and the limit of 10,000 years means `to` − `from` + 1 ≤ 10,000, whether or not numbers are skipped.
- `parse`: a label that names a skipped number gives no candidate from that template.
- `explain` names the regime or transition that the date falls in. As for every `explain` string, the wording is not part of the API.
- `dimension` and `dimension_csv` have the same columns as for any calendar.

### `parse`

1. Each template of each scheme is compiled to an exact, case-sensitive pattern. `{yyyy}` matches 4 digits, `{yy}`, `{yy_next}` and `{yy_end}` 2 digits, `{pp}` and `{ww}` 2 digits, and `{q}` a digit 1–9 optionally followed by a second digit (no leading zero). `{era}` matches the name of any era of the scheme, and `{era_year}` the scheme's `eras.year_one` text, which means 1, or 1 to 9 digits without a leading zero.
2. A template *matches* the label when its pattern matches the whole label. Each match names a fiscal year number: in a template with `{era}`, the era's `year_one` plus the value of `{era_year}` minus one, with the scheme's `offset` removed; otherwise the value of `{yyyy}`, or, in a template without `{yyyy}`, the value of `{yy}` resolved through the scheme's `century_pivot`, with the scheme's `offset` removed. The match is *out of range* when that number is below the first or above the last supported year number under that scheme (also without `offset`), and *in range* otherwise. A number skipped at a change of rule lies between the first and last supported numbers, so a match that names it is in range.
3. An in-range match yields a candidate when its values are consistent, that is, when all of these hold:
   - a fiscal year has the year number the match names;
   - the value of `{q}`, `{pp}` or `{ww}` is between 1 and the number of quarters, periods or weeks in that fiscal year;
   - when `{yyyy}` and `{yy}` both appear, `{yy}` equals `{yyyy}` mod 100;
   - when `{yy_next}` appears, it equals (`{yyyy}` + 1) mod 100, or, in a template without `{yyyy}`, (the year that `century_pivot` resolves `{yy}` to + 1) mod 100;
   - when `{yy_end}` appears, it equals the calendar year of that fiscal year's last day mod 100;
   - when `{era}` appears, the era it matched is the era that labels that year number, and any `{yyyy}` or `{yy}` names the same number.

   These checks run only on an in-range match, so a match that names a year outside the range is out of range whatever its two-digit years say. A match that names a skipped number yields no candidate, because no fiscal year has that number. An out-of-range match yields no candidate.
4. Candidates that denote the same period (same level and start) are merged.
5. One candidate: return its Period. More than one: `AMBIGUOUS_LABEL` with `details: {"candidates":[{"period":Period,"scheme":"…","level":"…"},…]}`, ordered by start date, then scheme name, then level (`year` first). None: `OUT_OF_RANGE` at `label` when there is at least one out-of-range match and no in-range match; otherwise `LABEL_NOT_RECOGNISED` at `label`. So a label that no template matches, or whose in-range matches all fail the checks of step 3, is `LABEL_NOT_RECOGNISED`, even when another template's match is out of range; and a label whose only matches name skipped numbers is `LABEL_NOT_RECOGNISED`.

### `dimension`

One row per day in `[start, end_exclusive)`. Columns, in order:

`date, calendar_id, fiscal_year, quarter, period, week, day_of_year, day_of_quarter, day_of_period, day_of_week, year_start, year_last_day, quarter_start, quarter_last_day, period_start, period_last_day, week_start, week_last_day, year_has_extra_week, period_has_extra_week, week_is_extra_week, period_of_quarter, week_of_quarter, week_of_period, year_seq, quarter_seq, period_seq, week_seq, days_in_year, days_in_quarter, days_in_period, weeks_in_year`

| Column | JSON type | Meaning |
| --- | --- | --- |
| `date` | string | The day, `YYYY-MM-DD`. |
| `calendar_id` | string | The calendar's `calendar_id`. |
| `fiscal_year` | integer | The `year` coordinate of the day's fiscal year: its number under the default scheme, `offset` included. |
| `quarter`, `period`, `week` | integer | The 1-based `index` of the day's quarter, period and week. |
| `day_of_year`, `day_of_quarter`, `day_of_period`, `day_of_week` | integer | As in Location. |
| `year_start`, `quarter_start`, `period_start`, `week_start` | string | The `start` of the day's year, quarter, period and week, `YYYY-MM-DD`. |
| `year_last_day`, `quarter_last_day`, `period_last_day`, `week_last_day` | string | Their `last_day`, `YYYY-MM-DD`. |
| `year_has_extra_week`, `period_has_extra_week` | boolean | `has_extra_week` of the day's year and period. |
| `week_is_extra_week` | boolean | `has_extra_week` of the day's week: true when the day is in the extra week. |
| `period_of_quarter` | integer | The 1-based position of the day's period among the regular periods of its quarter. |
| `week_of_quarter`, `week_of_period` | integer | 1 plus the number of days *d* with *P*`.start` < *d* ≤ the day on which *d* is `week.starts_on`, where *P* is the day's quarter or period. A quarter or period that starts mid-week therefore begins with a partial week 1. |
| `year_seq` | integer | The 1-based position of the day's fiscal year among the calendar's supported fiscal years, in date order. |
| `quarter_seq`, `period_seq`, `week_seq` | integer | The number of quarters, regular periods or weeks in every earlier supported fiscal year, plus the `index` of the day's quarter, period or week. Special periods are not counted. For any quarter, period or week *p* and integer *k*, the value for `shift(p, k)` is the value for *p* plus *k*. |
| `days_in_year`, `days_in_quarter`, `days_in_period` | integer | `days` of the day's year, quarter and period. |
| `weeks_in_year` | integer | The number of weeks in the day's fiscal year: the `index` of its last week. |

The fixed columns are never `null`. They are followed by one `label_<scheme>_<level>` column for every template, ordered by scheme name and then by level (`year`, `quarter`, `period`, `week`). A label that cannot be formatted, such as a `{yyyy}` year number outside 1–9999 or a year that no era labels, is `null` in JSON and an empty field in CSV.

In JSON each row is an object with those keys in that order. CSV output follows RFC 4180 with a header row (present even when there are no rows), `\n` line endings, a final newline, booleans as `true`/`false`, and fields quoted only when they contain a comma, quote or line break.

### `check`

`check` compares the periods of a dataset with the calendar (ADR-0056). It takes:

| Argument | Meaning |
| --- | --- |
| `ends` | `"inclusive"` when each row's `end` is the period's last day, or `"exclusive"` when it is the day after it. It has no default. |
| `rows` | Array of at most 10,000 rows. |

A row is an object with `start` and `end`, both dates, and the name of its period: either `label`, or `level`, `year` and `index` (omitted or `null` for a year). A `null` value is the same as a missing key. A row with both `label` and `level`, or neither, is `INVALID_ARGUMENT`. Other keys are ignored.

The result has one entry per row, in the order of the rows, and the number of rows with each status:

```json
{"rows":[{"status":"mismatch","period":{…},"code":null,"candidates":[]},…],"counts":{"match":0,"mismatch":1,"unknown":0,"ambiguous":0}}
```

| `status` | When | `period` | `code` | `candidates` |
| --- | --- | --- | --- | --- |
| `match` | The row's `start` and `end` are the named period's. | The Period | `null` | `[]` |
| `mismatch` | The `start`, the `end` or both differ. | The Period, whose bounds are the expected ones | `null` | `[]` |
| `unknown` | The label or coordinates denote no period. | `null` | `LABEL_NOT_RECOGNISED`, `OUT_OF_RANGE` or `PERIOD_NOT_FOUND`, as [`parse`](#parse) or [`period`](#period-1) gives it | `[]` |
| `ambiguous` | The label denotes more than one period. | `null` | `AMBIGUOUS_LABEL` | Every candidate, as in the `details` of [`parse`](#parse) |

The dates of a row are only compared. They never choose between candidates, and no similar label or nearest period is suggested. An `end` before `start` is a mismatch, except for a [special period](#special-periods) with inclusive ends, whose last day is the day before its `start`.

The ambiguous rows of one call have at most 100,000 candidates in all; more is `INVALID_ARGUMENT` at `rows`. Rows are read in order, so whichever comes first, this limit or a row that cannot be read, gives the error.

A row that cannot be read fails the whole operation with one error, for the first such row. In a row, the checks run in this order: that it is an object with one kind of name; the JSON types of `label`, or of `level`, `year` and `index`; `start`; `end`; and then, when the fiscal year exists, that `index` is given for a quarter, period or week and not for a year (`INVALID_ARGUMENT` at `index`). A `year` or `index` that is an integer too large to represent, or a negative `index` of a quarter, period or week, denotes no period, so its row is `unknown`.

### `infer`

`infer` finds the definitions that fit known dates ([ADR-0047](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0047-describe-and-infer)). Its arguments are one JSON object:

| Argument | Meaning |
| --- | --- |
| `year_ends` | Array of 1 to 400 dates, each the last day of a fiscal year, in any order. |
| `quarter_ends` | Array of at most 400 dates, each the last day of a quarter, in any order. Absent, `null` and `[]` mean that none is known. The last quarter of a year ends on the year's last day, so a year end may be listed here too. |

It tries these definitions, and no others:

- **Years.** `fixed_date` years that start on day 1 to 28 of any month, and `week_based` years whose anchor has `edge` `"end"`, any `month`, `day` `"last"`, and `rule` `"last"` or `"nearest"`, with any `week.starts_on`. A year that starts on the weekday on or before, or nearest, the 1st of a month is the same as one of these, because it ends the day before.
- **Subdivisions.** In a `fixed_date` year, `calendar_months` with `quarters` `[3,3,3,3]`. In a `week_based` year, 12 periods of 4-4-5, 4-5-4 or 5-4-4 weeks with `quarters` `[3,3,3,3]`, and 13 periods of 4 weeks with `quarters` `[3,3,3,4]`, `[4,3,3,3]`, `[3,4,3,3]` or `[3,3,4,3]`. The extra week goes to the last period of quarter 4, 1, 2 or 3.

It does not try `table`, `anchored` and stub shapes, `exceptions`, `special_periods`, a start day of 29 to 31, or any other anchor. So an empty result means only that no definition listed here fits.

The result is `{"candidates":[…]}`. It holds every definition above that gives **all** the dates, at most 57, and none when nothing fits:

```json
{"definition":{…},"undetermined":["naming","subdivision"],"diverges":{"date":"2024-01-27","level":"year","this_candidate":false}}
```

| Key | Meaning |
| --- | --- |
| `definition` | A complete, valid definition in canonical form, as an object. |
| `undetermined` | The paths in `definition` whose values are placeholders, because the dates cannot decide them. Replace or confirm each one before using the definition. |
| `diverges` | `null` for the first candidate. For each other one, the earliest day, from the earliest given date on, that ends a `level` (`year`, `quarter` or `period`) in only one of this candidate and the first; `this_candidate` is true when that is this candidate. It is also `null` when they agree up to the end of the supported range. Without `quarter_ends` only year ends are compared. |

`undetermined` holds:

- `naming`, always. The placeholder is one scheme, `fy`, that numbers each year by the calendar year of its last day (by `majority` for a week-based year that ends near 31 December, which can end in either year).
- `subdivision`, when no `quarter_ends` are given. The placeholder is `calendar_months` in a `fixed_date` year and 4-4-5 with the extra week in period 12 in a `week_based` year.
- `subdivision.extra_week.period`, in a `week_based` year with `quarter_ends`. Each quarter that can hold the extra week is a candidate of its own, and the placeholder is that quarter's last period.
- `week.starts_on`, in a `fixed_date` year. The placeholder is `monday`.

Every candidate gives every date, so the dates do not rank one above another: they are tied. The order is a fixed convention, not evidence: a `fixed_date` year that starts on day 1; then `week_based` years by `rule` (`last` first), `month`, subdivision and quarter of the extra week, in the orders above; then a `fixed_date` year that starts on another day. To choose between candidates, find out whether the first one's `level` ends on a `diverges` date, and call `infer` again with the new date.

## Error catalogue

| Code | Raised by | When |
| --- | --- | --- |
| `INVALID_JSON` | validate | The definition is not valid JSON, is not an object, or repeats a key in some object. |
| `UNKNOWN_FIELD` | validate | A field the format does not define. |
| `MISSING_FIELD` | validate | A required field is absent. |
| `INVALID_TYPE` | validate | A field has the wrong JSON type. |
| `INVALID_VALUE` | validate | A value is outside its allowed set or range. |
| `UNSUPPORTED_SPEC_VERSION` | validate | `spec_version` is not 1. |
| `UNSUPPORTED_FEATURE` | validate | A reserved part of the format is used; the hint names the planned release, or says that none is scheduled. |
| `UNSUPPORTED_COMBINATION` | validate | A subdivision type is not valid inside the year type, or `extra_week` is given in a stub year, which has no 53rd week. |
| `WEEKS_SUM_MISMATCH` | validate | `periods` does not sum to 52, or a `week_pattern` transition's `periods` does not sum to the transition's number of weeks. |
| `QUARTERS_SUM_MISMATCH` | validate | `quarters` does not sum to the number of periods, which for a `calendar_months` transition is its number of months, and for a `table` subdivision the number of listed periods in each fiscal year. |
| `EXTRA_WEEK_MISSING` | validate | A week-based year has no `extra_week`. |
| `EXTRA_WEEK_OUT_OF_RANGE` | validate | `extra_week.period` names a period the year does not have. |
| `SHORT_MONTH_POLICY_MISSING` | validate | `start.day` is 29–31 and `short_month` is absent. |
| `SUBDIVISION_YEAR_MISMATCH` | validate | `month_start_day` differs from `year.start.day`; or a `table` subdivision's first or last boundary is not a fiscal year boundary, or a fiscal year boundary between them is not listed; or a transition's subdivision does not fit its dates: a `calendar_months` transition's `month_start_day` differs from the day of `transition.start` or of `from`, or a `week_pattern` transition does not start on `week.starts_on` or is not a whole number of weeks. |
| `TABLE_NOT_INCREASING` | validate | An entry of a `table` year's or `table` subdivision's `boundaries` is on or before the entry before it. |
| `STUB_WITHOUT_FIXED_YEAR` | validate | `subdivision.stub` is given in a `week_based` year, which has no partial weeks. |
| `STUB_OUT_OF_BOUNDS` | validate | In some fiscal year of the supported range, the first or last period of a stub year is empty, or differs from its length in `periods` by seven days or more. |
| `RULE_CONFLICT` | validate | In some fiscal year of the supported range, an `anchored` subdivision's last period does not end with the year, or one of its periods is empty; every such year in `details`. |
| `DEFAULT_SCHEME_MISSING` | validate | `naming.default` is not a scheme name. |
| `INVALID_TEMPLATE` | validate | A template has no year placeholder, an unknown or misplaced placeholder, or unbalanced braces. |
| `CENTURY_PIVOT_MISSING` | validate | A two-digit year template has no `century_pivot`. |
| `YEAR_NUMBER_COLLISION` | validate | A scheme gives two fiscal years the same number, skips a number between two fiscal years of the same regime, or does not increase the number across a change of rule. |
| `MAJORITY_TIE` | validate | A `majority` scheme meets a fiscal year in which no calendar year holds more than half of the days, such as one split evenly between two calendar years. |
| `EXCEPTIONS_OVERLAP` | validate | A history entry's change point (its `transition.start`, or its `from` when it has no transition) is on or before the previous entry's `from`. |
| `CHANGE_NOT_ON_BOUNDARY` | validate | A history entry's change point is not the first day of a fiscal year under the previous regime's rule, or its `from` is not the first day of a fiscal year under its own rule. |
| `INVALID_DATE` | any date argument | Not a valid `YYYY-MM-DD` civil date. |
| `TIMESTAMP_REJECTED` | bindings | A timestamp type (`datetime.datetime`, pandas `Timestamp`, JS `Date`, `Temporal.PlainDateTime`, `Temporal.ZonedDateTime` or `Temporal.Instant`) was passed. The hint says to convert it to a date in the intended time zone first. |
| `INVALID_ARGUMENT` | any | An argument is missing, of the wrong type or out of its allowed range, or names a period the operation cannot act on, such as a special period passed to `shift`. |
| `OUT_OF_RANGE` | any | The fiscal year involved is outside the supported range. |
| `PERIOD_NOT_FOUND` | period, shift, parent, children, format | No period has those coordinates. |
| `LEVEL_NOT_NESTED` | children | The requested level does not nest inside the period. |
| `SCHEME_NOT_FOUND` | format | No scheme has that name. |
| `TEMPLATE_MISSING` | format | The scheme has no template for the period's level. |
| `ERA_NOT_DEFINED` | format | The template has `{era}`, and no era of the scheme labels the period's fiscal year, because its number is before the first era's `first_year` ([Eras](definition-v1.md#eras)). |
| `LABEL_NOT_RECOGNISED` | parse | No template matches the label. |
| `AMBIGUOUS_LABEL` | parse | More than one period matches; candidates in `details`. |
| `INTERNAL` | C ABI, Go | An unwinding panic was caught at the C ABI boundary, or a package loaded a native library with a different major ABI version. The Go package also uses it for a panic in the core. |
