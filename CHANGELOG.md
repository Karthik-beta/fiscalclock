# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Breaking:** `dimension` and `dimension_csv` add eleven columns after `week_is_extra_week` and before the label columns, as [ADR-0042](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0042-dimension-columns-for-0-4) decides ([#175](https://github.com/Karthik-beta/fiscalclock/issues/175)): `period_of_quarter`, `week_of_quarter`, `week_of_period`, `year_seq`, `quarter_seq`, `period_seq`, `week_seq`, `days_in_year`, `days_in_quarter`, `days_in_period` and `weeks_in_year`. Code that reads columns by position, or CSV loaders with a fixed column list, must be updated; the label columns move eleven places right. In Rust, `DimensionRow` gains a public field for each column that is not already in `Location`, and `FIXED_COLUMNS` has 32 entries. The `dimension` vectors in `conformance/vectors/` gain the columns; no value of an existing column changes.
- **Breaking, types only:** the npm and Python packages give closed and named types where `spec/` fixes the shape, as [ADR-0030](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0030-type-safe-public-api-in-every-package) decides ([#38](https://github.com/Karthik-beta/fiscalclock/issues/38)). An error's `code` is an `ErrorCode` string-literal union in TypeScript and a `Literal` in Python, listing the error catalogue. `dimension` returns `DimensionRow`, `explain` returns `Explanation`, `validate` returns `ValidateOk` or `ValidateErrors`, and error `details` are `Candidate` lists, year numbers or `RuleConflict` years. Python's period arguments are a `Period` or a `PeriodRef`. Code that relied on the wider types may no longer type-check; nothing changes at run time, and the `*_json` methods still return the core's JSON unchanged.

### Added

- Consumer-side type checks in CI: `bindings/python/typecheck/usage.py` with `mypy --strict`, and `bindings/js/typecheck/usage.ts` under `nodenext`, `bundler` and `node10` resolution (`npm run typecheck`), each with lines that must fail. `scripts/check_binding_types.py` checks that the bindings' error codes, levels and dimension columns equal the Rust core's.
- Website: a "Compared with other tools" page on when pandas FY5253 offsets, dbt-date, the fiscalyear package or Power BI fit better than fiscalclock, with the source for each point.
- Release files are built, tested and attested in the reusable workflow `.github/workflows/build.yml`, which signs their build provenance, following GitHub's route to SLSA v1.0 Build Level 3. `gh attestation verify` with `--signer-workflow Karthik-beta/fiscalclock/.github/workflows/build.yml` checks the signer ([RELEASING.md](RELEASING.md)).
- The npm package includes `dist/fiscalclock.cdx.json`, a CycloneDX SBOM of the Rust crates compiled into its WebAssembly, as each Python wheel already includes the SBOM maturin writes.
- Each GitHub release includes `fiscalclock-<version>.sigstore.json`, the Sigstore-signed bundle of the release files' build provenance attestation, so `gh attestation verify --bundle` can check a file against it.
- Website: a "Common calendars" section with pages for an April to March financial year, a 4-4-5 calendar and the 4-5-4 retail calendar, each with a definition and tested examples in Python, JavaScript and Rust.
- Website: a "Calendar tables to download" page with date dimension CSV files for fiscal 2015 to 2035 of the April to March, 4-4-5 and 4-5-4 retail example definitions, written at build time by the published npm package. The build fails unless every row's fiscal year and year bounds agree with each definition's year rule, worked out separately, and the 4-5-4 rule agrees with the independent oracle's year bounds.
- Website: the playground downloads the fiscal year it draws as a date dimension CSV, one row per day, from the `dimension_csv` operation running in the browser.

### Security

- The Rust core requires `serde_json` 1.0.157 or later, which fixes [RUSTSEC-2026-0650](https://osv.dev/RUSTSEC-2026-0650) (a crafted input could get past the parser's nesting limit and overflow the stack), [RUSTSEC-2026-0649](https://osv.dev/RUSTSEC-2026-0649) and [RUSTSEC-2026-0659](https://osv.dev/RUSTSEC-2026-0659). fiscalclock parses user-supplied JSON with `serde_json`; whether these could be reached through its own parser was not checked. The Cargo lock files of the workspace, the fuzz targets and the website examples use 1.0.157.

## [0.3.0] - 2026-12-06

### Added

- Table years and the `table` subdivision: `year.type: "table"` lists each fiscal year's first day, and `subdivision.type: "table"` lists each period's first day, in any year type, for calendars whose years or periods follow no rule, such as ERP period tables. A rule with a table produces only the fiscal years its table covers; any other date is `OUT_OF_RANGE`. Both work at the top level and in `exceptions.history` entries ([spec](spec/definition-v1.md#type-table), [ADR-0022](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0022-table-years-with-period-boundaries), [#85](https://github.com/Karthik-beta/fiscalclock/issues/85)).
- Stub years: a `week_pattern` subdivision inside a `fixed_date` year with `subdivision.stub`, whose `anchor` places the week grid and whose first and last periods absorb the partial weeks, for calendars such as Vishay's 13-week quarters in a 1 January to 31 December year. They work at the top level and in `exceptions.history` entries. A `week_pattern` may now have 4 periods, one per quarter, in any year type ([spec](spec/definition-v1.md#stub-years), [ADR-0024](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0024-stub-semantics), [#86](https://github.com/Karthik-beta/fiscalclock/issues/86)).
- The validation codes `STUB_WITHOUT_FIXED_YEAR`, for `stub` in a `week_based` year, and `STUB_OUT_OF_BOUNDS`, for a stub period that is empty or seven days or more from its nominal length in some year ([error catalogue](spec/api-v1.md#error-catalogue)).
- A cited conformance vector for Vishay's reported quarter ends in 2024 to 2026, [`vishay-10q-quarter-ends.json`](conformance/vectors/cited/vishay-10q-quarter-ends.json). Its stub anchor stays illustrative, because the filings give the dates but not the rule.
- The `anchored` subdivision: inside a `week_based` year, each period ends on the week end that `anchor` picks from a day of the calendar month that `months` lists for it, so periods can change length from year to year, as the broadcast calendar's months do. It works at the top level and in `exceptions.history` entries ([spec](spec/definition-v1.md#type-anchored), [ADR-0033](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0033-anchored-subdivision-and-rule-conflict), [#87](https://github.com/Karthik-beta/fiscalclock/issues/87)).
- The validation code `RULE_CONFLICT`, for an `anchored` subdivision whose last period does not end with its fiscal year, or which has an empty period, in some year of the supported range. `details.years` lists every such year by its dates ([error catalogue](spec/api-v1.md#error-catalogue)). Rust: `Details::Conflicts` and `RuleConflict`.
- Conformance vectors for the broadcast calendar, checked against checks C10 to C14, and a cited vector for Care.com's fiscal 2019 rules, [`care-com-10q-rule-conflict.json`](conformance/vectors/cited/care-com-10q-rule-conflict.json), which expects `RULE_CONFLICT` with the 4275 conflicting years that new check C23 counts.
- Special periods: `subdivision.special_periods` (1 to 4) adds empty periods after the last regular period of each fiscal year, for ERP closing periods such as SAP's periods 13 to 16. Each has `start` and `end_exclusive` equal to the year's end, belongs to the last quarter, can be read with `period`, listed by `children`, formatted and parsed, but is never returned by `locate` and has no `dimension` row. `shift` skips them, and shifting one is `INVALID_ARGUMENT` ([spec](spec/definition-v1.md#special-periods), [API](spec/api-v1.md#special-periods), [ADR-0034](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0034-special-periods), [#89](https://github.com/Karthik-beta/fiscalclock/issues/89)).
- Era naming: a scheme's `eras` lists eras with the year number each starts counting from and the first year it labels, and the template placeholders `{era}` and `{era_year}` write a fiscal year as, for example, 令和8年度. `parse` reads such labels back, and `eras.year_one` sets the text for year 1, such as 元 ([spec](spec/definition-v1.md#eras), [ADR-0037](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0037-eras-and-templates-ambiguous), [#90](https://github.com/Karthik-beta/fiscalclock/issues/90)).
- The error code `ERA_NOT_DEFINED`, from `format` for a year before the first era; the `dimension` column is `null` for such a year ([error catalogue](spec/api-v1.md#error-catalogue)). A cited conformance vector, [`japan-era-fiscal-years.json`](conformance/vectors/cited/japan-era-fiscal-years.json), checks labels that public Japanese sources print.
- The validation code `TABLE_NOT_INCREASING`, for a `boundaries` entry on or before the one before it. `SUBDIVISION_YEAR_MISMATCH` and `QUARTERS_SUM_MISMATCH` also report a `table` subdivision that does not tile its fiscal years ([error catalogue](spec/api-v1.md#error-catalogue)).

### Changed

- A `week_pattern` subdivision inside a `fixed_date` year without `stub` is `MISSING_FIELD` at `subdivision.stub` instead of `UNSUPPORTED_COMBINATION` at `subdivision.type`, as ADR-0024 decides. The two error vectors that expected `UNSUPPORTED_COMBINATION` are replaced by vectors that expect `MISSING_FIELD` ([#86](https://github.com/Karthik-beta/fiscalclock/issues/86)). `stub` in a `calendar_months` or `table` subdivision or in a transition stays `UNSUPPORTED_FEATURE`, with a hint that no release is scheduled for it there.
- `subdivision.type: "anchored"` in a transition is `UNSUPPORTED_COMBINATION` instead of `UNSUPPORTED_FEATURE`, as ADR-0033 decides; the error vector that expected `UNSUPPORTED_FEATURE` is replaced by one that expects `UNSUPPORTED_COMBINATION` ([#87](https://github.com/Karthik-beta/fiscalclock/issues/87)).
- `subdivision.special_periods` in a transition is `UNSUPPORTED_COMBINATION` instead of `UNSUPPORTED_FEATURE`, and in a `table` subdivision it is `UNSUPPORTED_COMBINATION`, as ADR-0034 decides; the error vector that expected `UNSUPPORTED_FEATURE` is replaced ([#89](https://github.com/Karthik-beta/fiscalclock/issues/89)).
- A scheme's `eras` is no longer `UNSUPPORTED_FEATURE`, and `eras: null` means absent. The error vector that expected `UNSUPPORTED_FEATURE` is replaced by one that expects `INVALID_TYPE` for a non-object `eras` ([#90](https://github.com/Karthik-beta/fiscalclock/issues/90)).
- `parse` no longer merges two matches that share a level and `start` but differ in `index`. Only special periods can do that, so every result for a definition that 0.2.0 accepts is unchanged.
- `year_number: "table"` is `INVALID_VALUE` instead of `UNSUPPORTED_FEATURE`: table years are numbered by `start`, `end` or `majority` like any other year, as ADR-0022 decides. The error vector that expected `UNSUPPORTED_FEATURE` now expects `INVALID_VALUE` ([#85](https://github.com/Karthik-beta/fiscalclock/issues/85)).
- The `OUT_OF_RANGE` hint now says that a calendar with a table covers only the fiscal years its table lists, and the `LEVEL_NOT_NESTED` message for weeks names a `table` subdivision when that is the cause. Messages and hints are not part of the API; every successful output for a definition that 0.2.0 accepts is unchanged, as the unchanged conformance vectors show.

- The `UNSUPPORTED_FEATURE` hint for `extra_week.standalone`, `extra_week.by_year`, `week.numbering: "first_full"` and `exceptions.overrides` now says that no release is scheduled, instead of naming 0.3. ADRs 0035, 0036 and 0038 defer them because no cited calendar needs them ([#83](https://github.com/Karthik-beta/fiscalclock/issues/83)). Hints are not part of the API.
- `UNSUPPORTED_FEATURE` messages for reserved fields no longer name fiscalclock 0.2, and the `YEAR_NUMBER_COLLISION` hint no longer says table numbering is planned, since ADR-0022 numbers table years like any other ([#91](https://github.com/Karthik-beta/fiscalclock/issues/91)). Messages and hints are not part of the API.
- Every conformance case of 0.2.0 that expects a successful result gives the same result in 0.3.0: run against the 0.3.0 core, the `v0.2.0` tag's vectors pass 11,296 of 11,303 cases. The 7 that differ expect `UNSUPPORTED_FEATURE` or `UNSUPPORTED_COMBINATION` for features that 0.3.0 implements (table years, stubs, anchored subdivisions, special periods and eras); their replacements are listed above. Some messages and hints changed.

## [0.2.0] - 2026-11-15

### Added

- A documentation site at <https://fiscalclock.karthik.nz>, with guides, a date lookup on the first screen, a playground, and code examples in Rust, Python and JavaScript that CI runs against their expected output ([#40](https://github.com/Karthik-beta/fiscalclock/pull/40), [#41](https://github.com/Karthik-beta/fiscalclock/pull/41)).
- The fiscalclock visual identity: logo, icons, README banners and design tokens, in [`assets/brand/`](assets/brand/README.md) and on the wiki's [Design system](https://github.com/Karthik-beta/fiscalclock/wiki/Design-System) page ([#39](https://github.com/Karthik-beta/fiscalclock/pull/39)).
- A machine-readable evidence register, [`research/evidence/`](research/evidence/README.md), that records the source or check behind every factual claim and checks quotes against their sources.
- Cited conformance vectors from the Kroger and Costco annual reports, and NRF's published 53-week years checked against the NRF 4-5-4 definition.
- Week-based year vectors from the `FY5253` offset of pandas 3.0.6, a second source that shares no code with the project's oracle.
- Cited conformance vectors for Indian listed companies (Reliance Industries, Procter & Gamble Hygiene and Health Care, Siemens Limited and ABB India), each quoting the company's own annual report, and filer records that also cover the transition periods of P&G Hygiene, Siemens Limited, Linde India and Thomas Cook (India) ([#42](https://github.com/Karthik-beta/fiscalclock/pull/42)).
- `exceptions.history`: a definition can change its year rule and subdivision on a date, and each change can lead in through one transition period with its own subdivision ([spec](spec/definition-v1.md#exceptions), [ADR-0032](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0032-year-rule-history-and-transitions)). `exceptions.overrides` stays reserved.
- The label placeholder `{yy_end}`: the last two digits of the calendar year in which the fiscal year ends, so `FY {yyyy}-{yy_end}` numbered by `"start"` gives "FY 2024-26" for an eighteen-month year from October 2024 to March 2026 ([spec](spec/definition-v1.md#templates)).
- The validation codes `EXCEPTIONS_OVERLAP` and `CHANGE_NOT_ON_BOUNDARY` ([error catalogue](spec/api-v1.md#error-catalogue)).
- Cited conformance vectors for the transition periods of P&G Hygiene (nine months to 31 March 2025), Siemens Limited (eighteen months to 31 March 2026) and Linde India (fifteen months to 31 March 2023), each quoting the company's annual report: [`pghh-annual-report-2024-25-transition.json`](conformance/vectors/cited/pghh-annual-report-2024-25-transition.json), [`siemens-india-annual-report-2024-26-transition.json`](conformance/vectors/cited/siemens-india-annual-report-2024-26-transition.json) and [`linde-india-annual-report-2022-23-transition.json`](conformance/vectors/cited/linde-india-annual-report-2022-23-transition.json).

### Changed

- The release workflow publishes to crates.io and npm with trusted publishing, as it already did to PyPI. The API tokens used to publish 0.1.0 have been removed ([#35](https://github.com/Karthik-beta/fiscalclock/issues/35)).
- The package READMEs list every member with its arguments and show how to read `FiscalclockError`, and the API spec documents `details.years`, more error paths and the type of each dimension column.
- Python: `Period.level` is typed as the `Level` literal instead of `str`, and the TypeScript `details` of an error as its documented shapes instead of `unknown`. Only type checkers see the difference.
- Python: `validate`, `validate_json`, `call_json` and the `FiscalCalendar` constructor release the GIL while the core runs, as `FiscalCalendar.call_json` and the methods already did.
- Year numbers may skip at a change of rule, and only there: Siemens Limited's years numbered by `"start"` run 2023, 2024 (the transition) and 2026. Within one rule they must still be consecutive ([spec](spec/definition-v1.md#year-numbers-must-be-unique); [ADR-0029](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0029-unique-year-numbers-and-majority-naming) as amended by ADR-0032).
- `shift` of a year by `n` moves `n` fiscal years along the calendar's sequence of years, which differs from `n` in the year number where a number is skipped ([API spec](spec/api-v1.md#calendars-whose-rule-changes)).
- `period` with a skipped year number returns `PERIOD_NOT_FOUND` at `year`, and `years(from, to)` returns only the fiscal years whose numbers lie in the range, so it is empty when every number in it is skipped. Numbers below the first or above the last supported number are still `OUT_OF_RANGE`.
- The `UNSUPPORTED_FEATURE` hints for reserved features name 0.3 instead of 0.2, because [ADR-0031](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0031-themed-releases) moved them. Hint wording is not part of the API.
- `exceptions: {}` is `MISSING_FIELD` at `exceptions.history`. In 0.1.0 any `exceptions` value was `UNSUPPORTED_FEATURE`.
- Every definition that 0.1.0 accepts keeps its meaning, canonical form and `calendar_id`, and every successful output is byte-identical. Definitions that 0.1.0 rejected may now be valid (`exceptions`, `{yy_end}`), and some messages and hints changed (reserved features now name 0.3).

### Fixed

- `parse` returned `OUT_OF_RANGE` instead of `LABEL_NOT_RECOGNISED` when one template's match named a fiscal year outside the supported range and another template's match named a year inside it but failed its index check or a two-digit year check. Conversely, a label whose only matches named years outside the range returned `LABEL_NOT_RECOGNISED` when such a match also failed a two-digit year check (`{yy}` against `{yyyy}`, or `{yy_next}`); it now returns `OUT_OF_RANGE`. The spec already said `OUT_OF_RANGE` exactly when every match names a year outside the range; it now defines a match and when it is out of range ([API spec](spec/api-v1.md#parse)).
- `parse` overflowed the stack and aborted the process when a template had many placeholders (200,000 in the test) and the label matched far enough into it. It now matches without recursion and returns the period or `LABEL_NOT_RECOGNISED`.
- `shift` of a week in a `fixed_date` calendar by `-9223372036854775808` panicked in debug builds of the Rust crate, and in release builds stepped through every earlier fiscal year before failing. It now returns `OUT_OF_RANGE` at `n` at once.
- Python and JavaScript raised a bare `TypeError`, `ValueError` or `UnicodeEncodeError`, instead of `FiscalclockError`, for an argument or definition with no JSON form: for example a numpy integer, `Decimal`, `bytes` or `BigInt`, a period given as a tuple or `null`, a period mapping that also holds dates, a cyclic definition, or a lone surrogate in a mapping or argument. They now raise `FiscalclockError` with the core's code and path, the same in both languages. A period mapping that also holds other values, such as `dataclasses.asdict(period)`, now works.
- Python: a `FiscalclockError` can be pickled and copied, so it can cross a process pool.
- Python: a lone surrogate in text passed to `validate`, `validate_json`, `call_json`, `FiscalCalendar.call_json` or the `FiscalCalendar` constructor raised `UnicodeEncodeError`. It now gives the same coded error as a lone surrogate in a mapping or argument, also when the surrogate follows a backslash ([test](bindings/python/tests/test_api.py)).
- npm: `package.json` has a top-level `types` field, so TypeScript projects that do not read `exports` can find the package's declarations ([`package.json`](bindings/js/package.json)).
- Python: a definition given as any `Mapping`, such as a `MappingProxyType`, is accepted like a `dict`. Before, a non-`dict` mapping failed with `MISSING_FIELD` and `UNKNOWN_FIELD` errors.
- Website: when fiscalclock cannot load in the browser, the date lookup and the playground say so, instead of keeping an old answer or showing "Loading fiscalclock…" forever.
- Website: the playground keeps the definition you typed when you follow a link to another part of the page, such as the skip link, and keeps working when the browser refuses to update the address.

## [0.1.0] - 2026-10-31

### Added

- Rust crate `fiscalclock`: definition format and API version 1, with fixed-date and week-based years, calendar-month and week-pattern subdivisions, naming schemes, validation with stable error codes, and the operations `validate`, `locate`, `period`, `shift`, `parent`, `children`, `years`, `format`, `parse`, `dimension`, `dimension_csv` and `explain`.
- Python package `fiscalclock` (CPython 3.10 and later, and free-threaded CPython 3.14) and npm package `fiscalclock` (Node.js 22 and later, and browsers), both returning the Rust core's JSON byte for byte.
- Conformance vectors from independent generators and cited sources, shared by all three packages.

[Unreleased]: https://github.com/Karthik-beta/fiscalclock/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Karthik-beta/fiscalclock/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Karthik-beta/fiscalclock/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.1.0
