# Assurance case

This document argues why fiscalclock meets the security expectations in [SECURITY.md](SECURITY.md). It states the threat model, the trust boundaries, the secure design principles the code follows, and how common implementation weaknesses are countered, with a pointer to the evidence for each claim. It describes `main` as of 8 Dec 2026; a claim that stops being true is a bug.

## What fiscalclock must guarantee

fiscalclock is a library. It takes a calendar definition (JSON), dates, labels and arguments from its caller and returns fiscal periods, labels and errors. It does no I/O, opens no network connections, reads no clock, environment variable or global state, and handles no credentials (design rules 3 and 6 in [AGENTS.md](AGENTS.md#design-rules)).

So the security requirements are:

1. **Availability.** No input makes a call panic, hang, recurse without bound or allocate without bound. Every failure is an error object with a code from [spec/api-v1.md](spec/api-v1.md).
2. **Integrity of results.** A valid input gives the result the specification defines, the same in Rust, Python, JavaScript, C and .NET; an input with more than one reading is an error, never a guess.
3. **Integrity of the packages.** What users install from crates.io, PyPI, npm and GitHub releases, and from NuGet once it is set up, is what this repository's reviewed source built.
4. **The documentation site** at <https://fiscalclock.karthik.nz> runs no script it did not ship, even when a playground URL carries a crafted definition.

## Threat model

| Threat | Example | Requirement |
| --- | --- | --- |
| Crafted definition, date, label or argument from an untrusted source (an application may pass user input straight through) | Deeply nested JSON, a huge year range, a label template that backtracks, an integer at the edge of its type | 1 |
| Crafted input meant to produce a plausible wrong date | A definition whose rules overlap, a label that matches two periods | 2 |
| Compromised dependency, CI workflow, maintainer token or release step | A malicious version of a dependency or GitHub Action; a tampered wheel | 3 |
| Script injection through the website | A playground URL whose definition contains HTML or script | 4 |

Out of scope: an attacker who controls the process that calls fiscalclock, and wrong dates caused by a definition that correctly encodes the wrong rules (that is a bug in the definition, reported as described in [SECURITY.md](SECURITY.md#scope)).

## Trust boundaries

1. **The public API.** Every argument crossing into the core through `fiscalclock::json` or the typed API is untrusted. The core validates it before computing anything.
2. **The bindings.** The Python, JavaScript and .NET bindings convert host-language values to the core's JSON API and return its JSON unchanged (design rule 9). Python's `locate_arrow` instead passes a column of dates to the typed API and returns its results as Arrow data. They hold no calendar logic, so they cannot bypass validation. They reject timestamps and other non-civil date types (design rule 4): with `TIMESTAMP_REJECTED` in Python and JavaScript, and at compile time in .NET.
3. **The build and release pipeline.** Source on `main` → GitHub Actions → crates.io, PyPI, npm, GitHub releases and, once it is set up, NuGet. Only reviewed, CI-passing commits reach `main`, and only the maintainer can create release tags.
4. **The website.** A static site; definitions run in the visitor's browser through the WebAssembly build, and no server receives them.

## Secure design principles applied

- **Least privilege and small attack surface.** The core has three dependencies (`serde`, `serde_json`, `sha2`, [crates/core/Cargo.toml](crates/core/Cargo.toml)), no I/O and no `unsafe` code: `#![forbid(unsafe_code)]` in [crates/core/src/lib.rs](crates/core/src/lib.rs). Every CI workflow sets its token to read-only or no permissions at the top, and only the jobs that publish or upload results are granted more.
- **Fail-safe defaults.** Unknown fields, missing fields and wrong types are errors (`UNKNOWN_FIELD`, `MISSING_FIELD`, `INVALID_TYPE`). Organisation-specific choices have no default and must be stated (design rule 10). Ambiguous input is an error that lists every candidate (design rule 8).
- **Complete mediation.** Every operation goes through the same validated `Definition`; there is no unvalidated path from the JSON API to the arithmetic.
- **Economy of mechanism.** All arithmetic lives once, in the Rust core; the bindings only convert types (design rule 9), and a cross-binding test compares their output byte for byte.
- **Separation of definition blocks.** `year`, `week`, `subdivision`, `naming` and `exceptions` are validated separately (design rule 2), which keeps each validator small enough to review.

## Common weaknesses countered

| Weakness (CWE) | Countermeasure | Evidence |
| --- | --- | --- |
| Memory safety (CWE-119 family) | The core is safe Rust only. The C ABI, `crates/ffi`, uses `unsafe` only to read the pointers it is given and to free what it returned; each use states why it is sound. The .NET package calls it with NUL-terminated copies of its text, and a `SafeHandle` frees each calendar once. The Python binding uses `unsafe` only in `arrow.rs` and `capsule.rs` in `bindings/python/src`, which read one Arrow column that another library exports and export one table; it trusts the pointers and lengths of that column, as the Arrow C data interface requires. | `#![forbid(unsafe_code)]` in [crates/core/src/lib.rs](crates/core/src/lib.rs); the boundary tests in `crates/ffi/src/lib.rs`; [bindings/dotnet/src/Native.cs](bindings/dotnet/src/Native.cs) and its tests; `#![deny(unsafe_code)]` in `bindings/python/src/lib.rs` and the tests in `bindings/python/tests/arrow/`; for `arrow.rs`, its tests under Miri (`.github/workflows/miri.yml`) and the fuzz target `arrow` with AddressSanitizer. No memory checker covers `capsule.rs`. |
| Uncontrolled recursion (CWE-674) | The label parser matches templates without recursion. | [#74](https://github.com/Karthik-beta/fiscalclock/pull/74); fuzz target `parse_label`. |
| Uncontrolled resource consumption (CWE-400) | Bounded inputs: offsets within ±1,000,000,000, `years` at most 10,000 years, a date dimension at most 146,097 days and 128 MiB of label text; `check` at most 10,000 rows and 100,000 candidates; at most 32 naming schemes, and 256 characters per label template or era text; dates end at 9999-12-31. | `OFFSET_LIMIT`, `MAX_SCHEMES` and `MAX_TEXT_CHARS` in [definition.rs](crates/core/src/definition.rs); `MAX_YEARS`, `MAX_DIMENSION_DAYS` and `MAX_LABEL_BYTES` in [calendar.rs](crates/core/src/calendar.rs); `MAX_ROWS` and `MAX_CANDIDATES` in [check.rs](crates/core/src/check.rs); `INVALID_ARGUMENT` rows in [spec/api-v1.md](spec/api-v1.md). |
| Integer overflow (CWE-190) | Inputs too large for the internal types return `OUT_OF_RANGE` or `PERIOD_NOT_FOUND` instead of wrapping. | [#44](https://github.com/Karthik-beta/fiscalclock/pull/44) (shifting by `i64::MIN`); unit and property tests in `crates/core/tests/`. |
| Panics on unexpected input (CWE-248) | Design rule 7: no code path panics. Coverage-guided fuzzing checks it. | 48.19 CPU hours over three targets with nothing found as of 6 Dec 2026 ([fuzz/README.md](fuzz/README.md#cpu-hours-so-far)). |
| Improper input validation (CWE-20) | Validation accepts only what [spec/definition-v1.md](spec/definition-v1.md) defines and rejects the rest with closed error codes; Python rejects lone surrogates and every value it cannot represent with a coded error. | [#72](https://github.com/Karthik-beta/fiscalclock/pull/72), [#46](https://github.com/Karthik-beta/fiscalclock/pull/46); conformance vectors in [conformance/vectors/](conformance/vectors/). |
| Wrong results (integrity) | Expected values come from cited filings or independent generators, never from fiscalclock; a slow day-by-day reference implementation is compared with the core. | [AGENTS.md](AGENTS.md#correctness-workflow); [conformance/generators/](conformance/generators/). |
| Cross-site scripting on the website (CWE-79) | A Content-Security-Policy with script hashes on every page; playground URL handling hardened. | [website/vercel.json](website/vercel.json), [website/scripts/csp-hashes.mjs](website/scripts/csp-hashes.mjs); [#75](https://github.com/Karthik-beta/fiscalclock/pull/75). |
| Vulnerable dependencies (CWE-1395) | Dependabot version and security updates; OpenSSF Scorecard's vulnerability check; lock files for every ecosystem. | [.github/dependabot.yml](.github/dependabot.yml); [#131](https://github.com/Karthik-beta/fiscalclock/pull/131). |
| Supply-chain tampering (CWE-494) | Actions pinned by commit SHA and CI pip installs pinned by hash; CodeQL and zizmor on every pull request; required reviews and the `ci-passed` check on `main`; tag rules so only the maintainer creates release tags and tags cannot move; trusted publishing with no stored registry tokens; a Sigstore-signed build provenance attestation for every release file; the crate rebuilt and compared byte for byte before publishing; immutable releases. | [.github/workflows/](.github/workflows/); [RELEASING.md](RELEASING.md); [README.md](README.md#why-you-can-check-the-results). |

## Proved properties

As of 28 Dec 2026, the properties below are proved. For all but the last row, [Kani](https://model-checking.github.io/kani/) checks each one for every input within the bounds, on the Rust code that ships, instead of trying examples ([ADR-0054](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0054-machine-checked-proofs)). In [kani.yml](.github/workflows/kani.yml), the job `kani` runs the harnesses on pull requests that change this code, and weekly. The job `slow` runs those that take more than 15 minutes (S), weekly and when started by hand. The harnesses are in [date/proofs.rs](crates/core/src/date/proofs.rs) (D), [timeline/proofs.rs](crates/core/src/timeline/proofs.rs) (T), [timeline/period_proofs.rs](crates/core/src/timeline/period_proofs.rs) (P), [timeline/table_proofs.rs](crates/core/src/timeline/table_proofs.rs) (B), [timeline/history_proofs.rs](crates/core/src/timeline/history_proofs.rs) (H) and [timeline/slow_proofs.rs](crates/core/src/timeline/slow_proofs.rs) (S).

| Property | Tool, CI job | Bounds | Assumptions | Harnesses |
| --- | --- | --- | --- | --- |
| A year, month and day make a date exactly when they are a supported date, and the date gives them back. | Kani, `kani` | Every `i32` year and `u32` month and day | None | D: `from_ymd_accepts_exactly_the_supported_dates_and_ymd_returns_them` |
| Each day number is one calendar date, the next number is the next date, and the weekday moves on by one. The range is 0001-01-01 to 9999-12-31. | Kani, `kani` | Every supported date | 1970-01-01 was a Thursday | D: `every_day_number_is_one_supported_date`, `the_next_day_number_is_the_next_calendar_date`, `the_range_runs_from_0001_01_01_to_9999_12_31`, `weekday_advances_by_one_each_day` |
| `checked_add_days` is exact, and returns nothing exactly when the result is outside the range. | Kani, `kani` | Every supported date, every `i64` number of days | None | D: `checked_add_days_is_exact_and_returns_none_exactly_outside_the_range` |
| A `fixed_date` year has 365 or 366 days and starts in its calendar year. | Kani, `kani` | Every month, day 1 to 31 and `short_month`; calendar years −4 to 10,004 | `short_month` is set exactly when the day is 29 or later | T: `civil_dates_are_consecutive_in_every_year_used`, `fixed_date_years_have_365_or_366_days`, `fixed_date_years_start_in_their_calendar_year` |
| A `week_based` year starts and ends on the day its anchor rule describes, and has 364 or 371 days. | Kani, `kani` | Every month, anchor day (1 to 28 or `"last"`), rule and `week.starts_on`; calendar years −4 to 10,004 | Joined by argument from the parts | T: `anchor_targets_are_the_day_named_in_the_month`, `anchor_targets_are_365_or_366_days_apart`, `pick_weekday_is_the_day_the_rule_describes`, `the_day_before_week_start_ends_a_week`, `picks_a_year_apart_are_364_or_371_days_apart` |
| `search_key` returns the `fixed_date` or `week_based` year that contains the date. | Kani, `kani` | Every such rule, every supported date | Joined by argument from the parts and the two rows above | T: `search_key_finds_the_date_when_five_years_cover_it`, `every_date_is_in_its_calendar_year`, `anchor_targets_are_in_their_calendar_year`, `fixed_date_years_start_in_their_calendar_year` |
| Weeks tile the fiscal year: week 1 starts with the year and ends before the next `week.starts_on` day, each later week starts on that day and has 7 days except the last, which may be partial, and the last ends with the year. `week_of` returns the only week that contains the date. | Kani, `kani` | Every first day, every length of 1 day or more within the supported dates, every `week.starts_on` | The year is not empty. That every later week starts on `week.starts_on` is joined by argument | T: `week_1_starts_with_the_year_and_ends_before_the_next_week_start`, `later_weeks_follow_on_and_have_7_days_except_the_last`, `seven_days_later_is_the_same_weekday`, `week_of_is_the_only_week_that_contains_the_date` |
| Regular periods tile the fiscal year, and `period_of` returns the only one that contains the date: **fiscal months** (`calendar_months`). | Kani, `kani` and `slow` | Every start day 1 to 31 and `short_month`, first months in calendar years −4 to 10,004, 1 to 120,120 months, so transitions too | Joined by argument from five parts | P: `fiscal_months_start_in_order`, `periods_of_months_run_from_one_month_start_to_the_next`, `fiscal_months_start_within_their_calendar_month_or_right_after_it`, `every_date_is_within_its_calendar_month`; S: `period_of_is_the_fiscal_month_that_contains_the_date` |
| Regular periods tile the fiscal year, and `period_of` returns the only one that contains the date: **runs of weeks** (`week_pattern`). | Kani, `kani` | 1 to 13 periods of any number of weeks, with or without the extra week, in any period | The year is as long as its weeks | P: `week_pattern_periods_tile_the_year`, `period_of_is_the_only_week_pattern_period_that_contains_the_date` |
| Regular periods tile the fiscal year, and `period_of` returns the only one that contains the date: **`stub`**. | Kani, `kani` | 2 to 13 periods of any number of weeks | The first and last periods are not empty, which validation checks (`STUB_OUT_OF_BOUNDS`) | P: `stub_year_periods_tile_the_year`, `period_of_is_the_only_stub_year_period_that_contains_the_date` |
| Regular periods tile the fiscal year, and `period_of` returns the only one that contains the date: **`anchored`**. | Kani, `kani` | 1 to 12 periods | The period starts increase and the last period ends with the year, which validation checks (`RULE_CONFLICT`) | P: `anchored_periods_tile_the_year`, `period_of_is_the_only_anchored_period_that_contains_the_date` |
| `year_in` builds a year as the rows above take it: the 12 fiscal months of a `fixed_date` year run from its first day to its end; a `week_based` year has the extra week exactly when it has 371 days; the first `anchored` period starts with the year; a `stub` year has the bounds of its rule, and its first period ends on the anchor date that `stub_anchor` gives. | Kani, `kani` and `slow` | Every such rule; calendar years −4 to 10,004 | None | S: `year_in_gives_a_fixed_date_year_its_fiscal_months`, `year_in_starts_the_first_anchored_period_with_the_year`, `year_in_ends_the_first_stub_period_at_the_anchor`; P: `year_in_gives_a_371_day_week_based_year_its_extra_week`, `year_in_gives_a_stub_year_its_first_and_last_day` |
| Quarters tile the regular periods, and `quarter_of_period` returns the only one that contains the period. `running_totals`, which quarters and runs of weeks start from, gives the sums of the first sizes. | Kani, `kani` | 1 to 13 quarters or periods | No quarter is empty | P: `quarters_tile_the_periods_and_quarter_of_period_is_the_only_one_that_contains_it`, `running_totals_are_the_sums_of_the_first_sizes` |
| The years listed in a `table` tile it, and `key_of` returns the only one that contains the date, or a key outside the table for a date outside it. | Kani, `kani` | Tables of 2 to 27 boundaries, so up to 26 years, from 0001-01-02 on | The boundaries increase, which validation checks | B: `listed_years_tile_the_table_and_key_of_is_the_only_one_that_contains_the_date` |
| Regular periods tile the fiscal year, and `period_of` returns the only one that contains the date: **`table`**. `year_in` gives a year the listed boundaries from its first day to its end. | Kani, `kani` | Tables of 2 to 27 boundaries in all, for one year of them | The boundaries increase, and every year starts and ends on one, with as many periods between them as `quarters` has, which validation checks. Joined by argument from the parts | B: `listed_periods_tile_the_year`, `period_of_is_the_only_listed_period_that_contains_the_date`, `year_in_gives_a_year_the_boundaries_from_its_first_day_to_its_end` |
| With `exceptions.history`, the segments that `Timeline::new` makes tile time from the first day of the first rule to the last of the last one, and their keys are consecutive. Each is a run of years of one rule, from the first day of its first year to the end of its last, or a transition. | Kani, `kani` | One and two entries, each with or without a transition; every rule is a `table` of two years, so a change can fall on its first, middle or last boundary | What validation checks: the changes are in order and on boundaries. Stand-ins for `push`, for the clone of a rule and for code that tables do not reach (below) | H: the six `new_makes_segments_that_tile_time_across_…`, `push_appends_the_segment_and_returns_the_key_after_it` |
| `year_at` returns the only fiscal year that contains the date, or nothing for a date outside them all, and `year_in` gives each year of a segment the bounds of its rule key. | Kani, `kani` | 1 to 5 segments, the most that two entries make, each of them a transition, because `year_at` finds a segment by its dates alone; within a segment, any run of years of a `table` of 26 | Joined by argument from the parts; `year_in` has a stand-in in the proofs of `year_at` | H: `year_at_picks_a_single_segment_exactly_when_it_contains_the_date`, the four `year_at_picks_the_only_one_of_…`, `year_at_returns_the_year_of_the_segment_that_contains_the_date`, `year_in_gives_every_year_of_a_segment_the_bounds_of_its_rule_key` |
| Without a history, the years of a `fixed_date` or `week_based` rule run from the first that starts on or after 0001-01-02 to the last that ends by 9999-12-30. | Kani, `kani` | Every such rule | None | H: `a_fixed_date_rule_has_every_supported_year`, `a_week_based_rule_has_every_supported_year` |
| The fiscal months of a `calendar_months` transition run from its first day to its end. | Kani, `kani` | Every transition within the supported dates | Both ends are on `month_start_day`, 1 to 28, and `quarters` add up to the months between them, which validation checks. Joined by argument | H: `year_in_counts_the_months_of_a_transition_from_the_month_of_its_start`, `a_date_up_to_day_28_starts_the_fiscal_month_of_its_own_month` |
| Every day in a supported fiscal year is in exactly one fiscal year, one regular period and one week, **in a Lean model written from the specification**. The theorems are about the model, not the Rust code; tests compare the two on a sample. | Lean 4, [lean.yml](.github/workflows/lean.yml) | Definitions without `exceptions`, with tables of any length | The model says what the specification says; the rest is in its README | [formal/README.md](formal/README.md) |

The week proofs do not depend on how the year's bounds were found, so they also cover table years and transitions of any length. In a year too short to reach the next `week.starts_on` day, week 1 ends with the year.

**Joined by argument.** A proof over a whole `week_based` rule did not finish in 25 minutes, and one over the weekday of every week did not finish in 15, so those proofs are split. So are the proofs of fiscal months and of listed periods. The comments in `timeline/proofs.rs`, `timeline/period_proofs.rs` and `timeline/table_proofs.rs` argue how the parts give the whole property. Kani does not check that argument, nor that each fiscal year ends where the next starts (both come from the same expression) or that `Timeline::year_in` passes its own bounds to the week code.

**Stand-ins.** One proof of `Timeline::new` with its list of segments ran out of memory, so the proofs in `timeline/history_proofs.rs` replace some functions with smaller ones:

- `push` checks that the new segment follows on from those before it, instead of adding it to the list. That the real `push` adds the segment it is given is proved for the first two segments of a list, and argued for longer ones.
- The clone of a rule copies the years of its table. That the derived `clone` does so too is assumed.
- `year_in` returns only the segment and the key that `year_at` asks for. The real `year_in` has its own proof.
- Code that these inputs should not reach, such as the bounds of `fixed_date` years, panics, so a proof fails if it is reached. The two proofs of what `year_in` makes of a `stub` year do this too.

That histories of rules other than tables tile time too is argued, not proved: `Timeline::new` uses a rule only through its year bounds, the year that contains a date, and its first and last supported years, which the rows above cover for `fixed_date` and `week_based` rules.

**Negative controls.** A proof can pass because it checks nothing, so each Kani proof is also run on code with a mistake in it. [kani_controls.py](scripts/kani_controls.py) makes one mistake at a time in `date.rs` or `timeline.rs`, such as taking `y - 2` out of `search_key` or letting the last week end a day after the year. It requires Kani to find an input for which one of that proof's own assertions fails; a compile error or a timeout does not count. [kani-controls.yml](.github/workflows/kani-controls.yml) runs all of them weekly, and `kani` fails if a proof has no control or no job runs it. In addition, the harnesses named `control_…` run the assertions of five `timeline.rs` proofs with a wrong input, on every run of `kani`.

A control shows that its proof notices one mistake, not every mistake. The steps joined by argument have no control: no proof covers `week_boundary` or the `week_bounds` of a `week_based` rule as a whole, so a mistake there is left to the tests.

The Lean theorems have controls too. [lean_controls.py](scripts/lean_controls.py) makes one mistake in the model's definitions for each of the 20 theorems that [formal/README.md](formal/README.md#what-is-proved) lists. A proof can also break only because its steps no longer match, so Lean must first show, with a counterexample, that the theorem is false for the changed model. The proof of the theorem, or of a lemma it uses, must then fail; an edit that does not build or a timeout does not count. [lean-controls.yml](.github/workflows/lean-controls.yml) runs all of them weekly, and `lean` fails if a theorem has no control. Each theorem has one mistake, so the mistakes under the theorems about periods are in `calendar_months` and `week_pattern` periods, not in `stub`, `anchored` or `table` ones.

**Assumed.** The definition passed validation, and Kani, its solver and the Rust compiler are correct.

**Not proved for the Rust code.** Tests cover these:

- a `table` with more than 27 boundaries;
- that `stub_anchor` gives the date the specification describes, and that `year_in` takes the later `anchored` periods from the anchors that validation checked;
- transitions with more than 13 quarters, or more than 13 periods in a `week_pattern`, and that `year_in` builds a `week_pattern` transition as the rows above take it;
- that a `fixed_date` year starts on the exact day that `start` and `short_month` name (its calendar year and its length are proved);
- histories with more than two entries, or with a rule that is not a `table`;
- that validation accepts exactly the definitions the specification allows;
- JSON parsing, labels, year numbers, `calendar_id`, explanations, `dimension` (with its weeks of a quarter and period) and `infer`;
- the bindings.

## Residual risks

- One person maintains the project and holds every publishing right ([GOVERNANCE.md](GOVERNANCE.md#maintainers)), so a compromised maintainer account is a single point of failure. The release environments' approval step and the tag rules limit what an automated attacker can publish, but not what the account itself can do.
- Fuzzing covers the definition and label parsers, not every operation's arguments.
- `explain.rs` and the error paths have the lowest test coverage in the core ([Testing strategy](https://github.com/Karthik-beta/fiscalclock/wiki/Testing-Strategy#coverage)).

## Security review, 9 Dec 2026

The maintainer reviewed the project against the security requirements and trust boundaries above, with an AI coding assistant. What was checked, and what was found:

| Check | Result |
| --- | --- |
| Open code scanning alerts | One code alert: CodeQL `js/bad-tag-filter` in `website/scripts/csp-hashes.mjs`, whose `<script>` match was case-sensitive, so an upper-case tag would have been left out of the Content-Security-Policy hashes. Fixed in [#140](https://github.com/Karthik-beta/fiscalclock/pull/140). The other open alerts are OpenSSF Scorecard's own results, not code. |
| Dependabot and secret scanning alerts | None open. |
| `cargo audit` | No vulnerabilities; serde, serde_core and serde_derive 1.0.229 were yanked. Updated to 1.0.230 in [#139](https://github.com/Karthik-beta/fiscalclock/pull/139). |
| `npm audit --omit=dev` in `bindings/js` and `website` | No vulnerabilities. |
| `unsafe` code in the core | None: `#![forbid(unsafe_code)]`. |
| `unwrap`, `expect`, `panic!`, `unreachable!` in `crates/core/src` | Only in the crate's doc example and its test module, not in library code. |
| Test coverage of `crates/core` | 95.20% of lines and 87.85% of branches (`cargo +nightly-2026-11-01 llvm-cov -p fiscalclock --locked --branch --summary-only`, cargo-llvm-cov 0.9.1, at commit `072b1a1`). |
| Website response headers | `Content-Security-Policy` with `frame-ancestors 'none'` and no `unsafe-inline` scripts, `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy` and `Permissions-Policy` on <https://fiscalclock.karthik.nz/>. |

The next review is due before 1.0.0, or within a year, whichever comes first.
