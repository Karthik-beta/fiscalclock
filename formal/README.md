# Lean model of fiscal years and weeks

A model of [`spec/definition-v1.md`](../spec/definition-v1.md) in [Lean 4](https://lean-lang.org/), and proofs about it. It was written from the spec, without reading the Rust code, so it is a second reading of the spec ([ADR-0054](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0054-machine-checked-proofs)).

**The theorems are about this model, not about the Rust code.** These properties are proved for the model. Nothing here proves that the Rust code computes the same results. A [test](#comparison-with-the-rust-core) compares the two on a sample.

## What is modelled

This is stage 1 of the ADR. [`FiscalModel/Model.lean`](FiscalModel/Model.lean) holds every definition, and all of them can be run.

- **Dates.** A day is an integer in the proleptic Gregorian calendar. Day 1 is 0001-01-01, so day 0 is the day before it.
- **`fixed_date` years,** with `short_month` `clamp` and `next`.
- **`week_based` years,** with every `edge`, `month`, `day` (1–28 or `"last"`) and `rule`.
- **Weeks** under `contains_start`, for every `starts_on`.
- **Validity.** `Definition.Valid` states which of these `year` blocks are valid. It can be decided by running it.

Not modelled: table years, subdivisions (periods and quarters), stub years, `exceptions`, naming, JSON parsing and error codes.

## What is proved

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

[`FiscalModel/Examples.lean`](FiscalModel/Examples.lean) also computes a few published dates, such as the 53-week years that the NRF lists. Those are single cases, not general theorems.

## What is assumed

- **The model says what the spec says.** A person has to compare `Model.lean` with the spec. `boundary_spec` and `secondWeekStart_spec` restate the least obvious formulas in the spec's words.
- **0001-01-01 is a Monday,** by the definition of `weekday`. `Examples.lean` checks it against one published weekday.
- **Lean's kernel** and its three standard axioms: `propext`, `Classical.choice` and `Quot.sound`. [`axioms.expected.txt`](axioms.expected.txt) lists the axioms of each theorem above.

## Where the spec leaves something open

The model takes the most literal reading, and marks each place in `Model.lean`.

1. **Calendar years before 1.** A `week_based` year is defined "for each calendar year *Y*", with no lower limit. The first supported year can start the day after a boundary whose target date is in December of the year before year 1. The model has a year 0 there, as the proleptic Gregorian calendar with [astronomical year numbering](https://en.wikipedia.org/wiki/Astronomical_year_numbering) does.
2. **"Wholly between 0001-01-02 and 9999-12-30".** The model includes both dates.
3. **Week 1 of a year shorter than a week.** The text ends week 1 the day before the next `starts_on` day, which could be after the end of the year. The model ends it with the year. No `fixed_date` or `week_based` year is that short.

## Comparison with the Rust core

[`crates/core/tests/lean_model.rs`](../crates/core/tests/lean_model.rs) asks the model and the crate the same questions and fails on any difference. **It is a test, not a proof:** it covers only the definitions and dates it tries.

- **Questions.** A definition and a date. The answer is the fiscal year's `start` and `end_exclusive`, the week number and the week's `start` and `end_exclusive`, or `OUT_OF_RANGE`. [`Compare.lean`](Compare.lean) answers for the model, from `Definition.locate`, `yearBounds` and `weekBounds`, and reports a definition that `Definition.Valid` rejects.
- **Definitions.** A pull request takes a random 400 `fixed_date` and 800 `week_based` definitions. The weekly and manual runs take all 2,856 `fixed_date` and all 14,616 `week_based` ones.
- **Dates.** The ends of 0001-01-01 to 9999-12-31, the edges of the first and last supported fiscal years, the edges of random fiscal years and of their first and last weeks, and random dates. The seed is fixed and printed.
- **Year numbering.** The crate also needs a `year_number`. The test takes the first of `"start"`, `"end"` and `"majority"` that validation accepts, and prints any definition for which it refuses all three.
- **Negative control.** After a successful comparison, the test alters one of the model's answers and checks that the comparison then fails.

Not compared: year numbers, periods, quarters, labels and everything [not modelled](#what-is-modelled).

## Checks

[`lean.yml`](../.github/workflows/lean.yml) runs for each pull request that changes this directory or the core files that decide the answers, weekly and on demand. It builds the proofs with warnings as errors, so an unfinished proof (`sorry`) fails, compares the output of [`Axioms.lean`](Axioms.lean) with `axioms.expected.txt`, replays the proofs through the kernel with `leanchecker`, and runs the comparison.

With the Lean version that [`lean-toolchain`](lean-toolchain) names, the same checks run from this directory:

```sh
lake build --wfail
lake env lean Axioms.lean | diff -u axioms.expected.txt -
lake env leanchecker FiscalModel
lake build --wfail compare
cd .. && LEAN_COMPARE_BIN="$PWD/formal/.lake/build/bin/compare" cargo test --release -p fiscalclock --test lean_model -- --ignored --nocapture
```
