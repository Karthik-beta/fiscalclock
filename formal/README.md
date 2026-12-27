# Lean model of fiscal years, periods and weeks

A model of [`spec/definition-v1.md`](../spec/definition-v1.md) in [Lean 4](https://lean-lang.org/), and proofs about it. It was written from the spec, without reading the Rust code, so it is a second reading of the spec ([ADR-0054](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0054-machine-checked-proofs)).

**The theorems are about this model, not about the Rust code.** These properties are proved for the model. Nothing here proves that the Rust code computes the same results. A [test](#comparison-with-the-rust-core) compares the two on a sample.

## What is modelled

These are stages 1 and 2 of the ADR. [`FiscalModel/Model.lean`](FiscalModel/Model.lean) holds the definitions of stage 1, and [`FiscalModel/Periods.lean`](FiscalModel/Periods.lean) those of stage 2. All of them can be run.

Stage 1, `Definition`:

- **Dates.** A day is an integer in the proleptic Gregorian calendar. Day 1 is 0001-01-01, so day 0 is the day before it.
- **`fixed_date` years,** with `short_month` `clamp` and `next`.
- **`week_based` years,** with every `edge`, `month`, `day` (1–28 or `"last"`) and `rule`.
- **Weeks** under `contains_start`, for every `starts_on`.
- **Validity.** `Definition.Valid` states which of these `year` blocks are valid. It can be decided by running it.

Stage 2, `Calendar`, a definition without `exceptions`:

- **Table years,** with any number of `boundaries`. A year that is not in the table is not a year of the calendar.
- **Regular periods** of every subdivision: `calendar_months`, `week_pattern` with its extra week, stub years, `anchored`, and `table` with any number of `boundaries`.
- **Special periods,** which are empty and come after the last regular period.
- **Validity.** `Calendar.Valid` holds the block-level checks of `year`, `week` and `subdivision`, and the cross-block checks behind `STUB_OUT_OF_BOUNDS`, `RULE_CONFLICT`, and the table rows of `SUBDIVISION_YEAR_MISMATCH` and `QUARTERS_SUM_MISMATCH`. It can be decided by running it.

Not modelled: `exceptions` (history and transitions, stage 3), the bounds of quarters, `naming` with its check that year numbers are unique, JSON parsing and error codes. A definition that the spec rejects only for its `naming` is valid here, so the theorems cover more definitions than the spec accepts, not fewer.

## What is proved

### Stage 1: fiscal years and weeks

"Valid" means `Definition.Valid`. Unless a row says otherwise, a theorem holds for every integer year and day, not only for the supported range.

| Theorem | In plain English |
| --- | --- |
| `Date.number_next`, `Date.next_valid`, `Date.number_day_one` | The date after an existing date exists and its day number is one higher, where "the date after" is defined by months and month lengths. 0001-01-01 is day 1. Together these fix the day number of every later date. |
| `boundary_spec` | The day chosen by `anchor.rule` has the right weekday. For `last` it is the latest such day on or before the target, for `first` the earliest on or after it, and for `nearest` it is at most three days away and closer than every other such day. |
| `secondWeekStart_spec` | Week 2 starts on the first `starts_on` day after the year's first day. |
| `fixedDate_year_length` | Every fiscal year of a valid `fixed_date` definition has 365 or 366 days. |
| `weekBased_year_length` | Every fiscal year of a valid `week_based` definition has 364 or 371 days. |
| `weekBased_whole_weeks` | Every such year has 52 or 53 weeks, and each of its weeks has 7 days. |
| `week_within` | Every week of a non-empty fiscal year has at least one day and lies inside the year. |
| `exactly_one_year_and_week` | For a valid definition, every day is in exactly one fiscal year, and in exactly one week of that year. |
| `supported_day_in_exactly_one_year_and_week` | The same for every day in a supported fiscal year, one that lies wholly between 0001-01-02 and 9999-12-30; the one fiscal year is that supported year. |
| `locate_eq_some_iff` | For a valid definition, `locate` returns year *y* and week *k* exactly when *y* is a supported fiscal year whose bounds contain the day and *k* is a week of *y* whose bounds contain it. |
| `locate_eq_none_iff` | For a valid definition, `locate` returns nothing exactly when the day is in no supported fiscal year. |

### Stage 2: periods and tables

"Valid" means `Calendar.Valid`, and a supported fiscal year is a year of the calendar that lies wholly between 0001-01-02 and 9999-12-30.

| Theorem | In plain English |
| --- | --- |
| `exactly_one_year_period_and_week` | For a valid definition without `exceptions`, every day in a supported fiscal year is in exactly one fiscal year of the calendar, exactly one regular period of that year and exactly one week of that year. |
| `regular_periods_tile` | In a supported fiscal year of a valid definition, the regular periods are numbered from 1 to `periodCount`. None is empty, period 1 starts with the year, each later period starts where the one before it ends, and the last one ends with the year. |
| `special_period_empty` | A special period holds no day. |
| `calendar_locate_eq_some_iff` | For a valid definition, `locate` returns year *y*, period *k* and week *w* exactly when *y* is a supported fiscal year whose bounds contain the day, *k* is a regular period of *y* whose bounds contain it, and *w* is a week of *y* whose bounds contain it. |
| `calendar_locate_eq_none_iff` | For a valid definition, `locate` returns nothing exactly when the day is in no supported fiscal year. |
| `firstTarget_spec` | The target date of a stub year or an `anchored` period is the first day on or after the given day that is the wanted day of the wanted month in some calendar year. |
| `first_of_next_month` | In the month count that `calendar_months` uses, each month starts the day after the last day of the month before it. |

For an `anchored` subdivision, the spec itself makes "the periods fill the year and none is empty" a condition of validity (`RULE_CONFLICT`). There, `regular_periods_tile` says that this check is enough, not that every set of anchors works. The same holds in part for the two stub periods and for tables.

### Examples

[`FiscalModel/Examples.lean`](FiscalModel/Examples.lean) and [`FiscalModel/PeriodExamples.lean`](FiscalModel/PeriodExamples.lean) also compute a few published dates, such as the 53-week years that the NRF lists and Vishay's quarter ends. Those are single cases, not general theorems. Lean's evaluator runs the ones in `PeriodExamples.lean`, so they are tests, not proofs.

## What is assumed

- **The model says what the spec says.** A person has to compare `Model.lean` and `Periods.lean` with the spec. `boundary_spec`, `secondWeekStart_spec` and `firstTarget_spec` restate the least obvious formulas in the spec's words.
- **0001-01-01 is a Monday,** by the definition of `weekday`. `Examples.lean` checks it against one published weekday.
- **Table entries are day numbers.** The model takes the dates of a table as integers from 0001-01-02 to 9999-12-31. Turning the `YYYY-MM-DD` strings into them is not modelled.
- **Lean's kernel** and its three standard axioms: `propext`, `Classical.choice` and `Quot.sound`. [`axioms.expected.txt`](axioms.expected.txt) lists the axioms of each theorem above.

## Where the spec leaves something open

The model takes the most literal reading, and marks each place in `Model.lean` or `Periods.lean`.

1. **Calendar years before 1.** A `week_based` year is defined "for each calendar year *Y*", with no lower limit. The first supported year can start the day after a boundary whose target date is in December of the year before year 1. The model has a year 0 there, as the proleptic Gregorian calendar with [astronomical year numbering](https://en.wikipedia.org/wiki/Astronomical_year_numbering) does.
2. **"Wholly between 0001-01-02 and 9999-12-30".** The model includes both dates.
3. **Week 1 of a year shorter than a week.** The text ends week 1 the day before the next `starts_on` day, which could be after the end of the year. The model ends it with the year. No `fixed_date` or `week_based` year is that short, but a table year can be: nothing in the spec sets a shortest table year.
4. **An empty stub period.** `STUB_OUT_OF_BOUNDS` applies when a stub period "is empty". The model also rejects one that would end before it starts, which `RULE_CONFLICT` names separately for `anchored` periods. Both readings reject the same definitions: a stub period is nominally at least a week long, so one with no days or fewer differs from that by seven days or more.

## Comparison with the Rust core

[`crates/core/tests/lean_model.rs`](../crates/core/tests/lean_model.rs) asks the model and the crate the same questions and fails on any difference. **It is a test, not a proof:** it covers only the definitions and dates it tries.

- **Questions.** A definition without `exceptions`: is it valid? And a date in a definition that both accept: which fiscal year, week and regular period hold it, and which special periods does that year have? The answer gives the `start` and `end_exclusive` of each and the number of each week and period, or `OUT_OF_RANGE`. [`Compare.lean`](Compare.lean) answers for the model, from `Calendar.Valid`, `Calendar.locate`, `yearBounds`, `weekBounds`, `periodBounds` and `specialBounds`.
- **Definitions.** Every subdivision in every year type that allows it. The table gives how many definitions each run takes. Quarters, week patterns and special periods are random.

  | Kind | Pull request | Weekly and manual |
  | --- | --- | --- |
  | `fixed_date` with `calendar_months` | 400 | all 2,856 `year` and `starts_on` choices |
  | `week_based` with `week_pattern` | 800 | all 14,616 `year` and `starts_on` choices |
  | `fixed_date` with `week_pattern` and `stub` | 200 | 2,000 |
  | `week_based` with `anchored` | 200 | 2,000 |
  | `table` with `table`, years of any length from one day | 300 | 3,000 |
  | `fixed_date` with `table` | 100 | 1,000 |
  | `week_based` with `table` | 100 | 1,000 |
  | One of these with one change, most of them invalid | 800 | 8,000 |

- **Invalid definitions.** Stub anchors just outside the bound, period anchors that do not match the year anchor, and the changed definitions, for example a table with an entry moved by a day. The test compares whether each side accepts the definition, not the error code, and fails if the crate never gives one of six codes, `STUB_OUT_OF_BOUNDS` and `RULE_CONFLICT` among them.
- **Dates.** The ends of 0001-01-01 to 9999-12-31, the edges of the calendar's first and last fiscal years, the edges of random fiscal years and of some of their weeks and periods, and random dates. The seed is fixed and printed.
- **Year numbering.** The crate also needs a `year_number`. The test takes the first of `"start"`, `"end"` and `"majority"` that validation accepts. When validation refuses all three, and for nothing else, the definition counts as valid but no date in it is compared. The test prints how many there are of each kind.
- **Negative control.** After a successful comparison, the test alters each word of one of the model's answers in turn, the period's number and bounds included, and one verdict on a definition, and checks that the comparison then fails each time.

Not compared: year numbers, quarters, labels, error codes and details, how the JSON is read, and everything [not modelled](#what-is-modelled).

## Checks

[`lean.yml`](../.github/workflows/lean.yml) runs for each pull request that changes this directory or the core files that decide the answers, weekly and on demand. It builds the proofs with warnings as errors, so an unfinished proof (`sorry`) fails, compares the output of [`Axioms.lean`](Axioms.lean) with `axioms.expected.txt`, replays the proofs through the kernel with `leanchecker`, and runs the comparison.

**Negative controls.** [`lean-controls.yml`](../.github/workflows/lean-controls.yml) runs [`lean_controls.py`](../scripts/lean_controls.py) weekly and on demand. For each theorem above it makes one mistake in `Model.lean` or `Periods.lean`. Lean must then derive a contradiction from the theorem's statement and a counterexample, and the build must report a failed proof in the theorem or in a lemma it uses. `lean.yml` fails if a theorem has no control or an edit no longer fits the definitions; add or update the entry in the script.

With the Lean version that [`lean-toolchain`](lean-toolchain) names, the same checks run from this directory:

```sh
lake build --wfail
lake env lean Axioms.lean | diff -u axioms.expected.txt -
lake env leanchecker FiscalModel
lake build --wfail compare
python3 -I ../scripts/lean_controls.py
cd .. && LEAN_COMPARE_BIN="$PWD/formal/.lake/build/bin/compare" cargo test --release -p fiscalclock --test lean_model -- --ignored --nocapture
```
