<h1>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/Karthik-beta/fiscalclock/main/assets/brand/readme/readme-banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/Karthik-beta/fiscalclock/main/assets/brand/readme/readme-banner-light.svg">
  <img alt="fiscalclock: fiscal calendar engine. Compute any fiscal calendar from a JSON definition." src="https://raw.githubusercontent.com/Karthik-beta/fiscalclock/main/assets/brand/readme/readme-banner.png" width="840">
</picture>
</h1>

[![CI](https://github.com/Karthik-beta/fiscalclock/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Karthik-beta/fiscalclock/actions/workflows/ci.yml)
[![Documentation](https://img.shields.io/badge/docs-fiscalclock.karthik.nz-blue)](https://fiscalclock.karthik.nz/)
[![crates.io](https://img.shields.io/crates/v/fiscalclock?label=crates.io)](https://crates.io/crates/fiscalclock)
[![PyPI](https://img.shields.io/pypi/v/fiscalclock?label=PyPI)](https://pypi.org/project/fiscalclock/)
[![npm](https://img.shields.io/npm/v/fiscalclock?label=npm)](https://www.npmjs.com/package/fiscalclock)

Fiscal years, quarters and 53-week years differ between organisations, so the same date can fall in different quarters. fiscalclock computes them from a JSON definition of your calendar, with the same results in Rust, Python and JavaScript.

With the [4-5-4 definition below](#what-a-definition-looks-like) saved as `nrf.json`:

```python
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("nrf.json").read_text())
here = cal.locate("2024-02-03")

print(f"{cal.format(here.quarter)}, period {here.period.index}, week {here.week.index}")
print(f"{cal.format(here.year)}: {here.year.start} to {here.year.last_day}, {here.year.weeks} weeks")
```

```text
Q4 FY2023, period 12, week 53
FY2023: 2023-01-29 to 2024-02-03, 53 weeks
```

## Packages

Every package is built from the same Rust core and returns the same JSON for the same input.

| Package | Install | Supports | Guide |
| --- | --- | --- | --- |
| Rust crate | `cargo add fiscalclock` | Rust 1.85 and later, `no_std` with `alloc` | [`crates/core`](crates/core/README.md) |
| Python package | `pip install fiscalclock` | CPython 3.10 and later, and free-threaded 3.14; wheels for Linux, macOS and Windows | [`bindings/python`](bindings/python/README.md) |
| npm package | `npm install fiscalclock` | Node.js 22 and later, and browsers (WebAssembly) | [`bindings/js`](bindings/js/README.md) |
| Go module | `go get github.com/Karthik-beta/fiscalclock-go` | Go 1.26 and later, without cgo | [`bindings/go`](bindings/go/README.md) |

`cal.dimension("2024-02-04", "2025-02-02")` returns one row per day, ready for a data frame (364 rows with the definition below). The [Python](bindings/python/README.md) and [npm](bindings/js/README.md) guides list every operation.

Install the command-line interface with `cargo install fiscalclock-cli --version 0.7.0 --locked` or download a prebuilt binary from the [0.7.0 release](https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.7.0). See the [CLI guide](docs/cli.md) for usage. From 0.5.0, each release also carries a library and header for [C and C++](crates/ffi/README.md), and the Python and npm packages include an MCP server for AI agents: see the [MCP guide](docs/mcp.md).

0.5.0 also added `describe`, `infer` and a compatibility module for the fiscalyear package. 0.6.0 added the `check` operation, which compares a dataset's period starts and ends with the calendar, a [dbt package](integrations/dbt/README.md), a [.NET package](bindings/dotnet/README.md), which is on the GitHub release and, as of 30 Dec 2026, not on NuGet, and a [pandas accessor](bindings/python/README.md#pandas). 0.7.0 added the Go package, and [`locate_arrow`](bindings/python/README.md#columns-of-dates) and a Polars namespace, which locate whole columns in one call from Python. If you are on 0.3, read [Upgrading from 0.3 to 0.4](docs/upgrading-to-0.4.md) first.

The [Roadmap](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap) lists what each release contains and the correctness gate it must pass.

**Status:** [0.7.0](https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.7.0) is the latest stable release as of 30 Dec 2026; the definition format and API are version 1 drafts that may change before 1.0 ([changelog](CHANGELOG.md), [design wiki](https://github.com/Karthik-beta/fiscalclock/wiki)).

## Why it exists

Real fiscal calendars vary in how the year is bounded (a fixed date, or a 52/53-week rule such as "the Saturday nearest 31 January"), how it is subdivided (calendar months, 4-4-5 week patterns, thirteen 4-week periods) and how it is named ("FY2026", "fiscal 2025", "FY 2025-26"). The [Analysis](https://github.com/Karthik-beta/fiscalclock/wiki/Analysis) page compares the tools it surveyed as of 31 Oct 2026. Java, Perl, Power BI, SAP and Elixir tools handle parts of this, but it found no open, data-defined engine shared across Rust, Python and JavaScript. fiscalclock aims to be that engine.

## What a definition looks like

This definition has the year and week structure of the NRF 4-5-4 retail calendar: years end on the Saturday nearest 31 January and are named by the calendar year in which they start. The conformance vector [`nrf-53-week-years.json`](conformance/vectors/cited/nrf-53-week-years.json) checks that structure against the 53-week years NRF publishes. Putting the 53rd week in period 12, and the label templates, are illustrative choices. It is an example, not a built-in: fiscalclock has no named calendars.

```json
{
  "spec_version": 1,
  "year": { "type": "week_based", "anchor": { "edge": "end", "month": 1, "day": "last", "rule": "nearest" } },
  "week": { "starts_on": "sunday", "numbering": "contains_start" },
  "subdivision": {
    "type": "week_pattern",
    "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
    "quarters": [3, 3, 3, 3],
    "extra_week": { "period": 12 }
  },
  "naming": {
    "default": "fy",
    "schemes": { "fy": { "year_number": "start", "templates": { "year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}" } } }
  }
}
```

The format is specified in [`spec/definition-v1.md`](spec/definition-v1.md).

## For coding agents

- **Skill:** `npx skills add Karthik-beta/fiscalclock` installs [`skills/fiscalclock/SKILL.md`](skills/fiscalclock/SKILL.md), which gives an agent the library's rules and working examples. The same text is the site's [guide for coding agents](https://fiscalclock.karthik.nz/guides/coding-agents/).
- **Context7:** the documentation is indexed as [`/karthik-beta/fiscalclock`](https://context7.com/karthik-beta/fiscalclock) for agents that use Context7.
- **llms.txt:** the documentation site publishes [`llms.txt`](https://fiscalclock.karthik.nz/llms.txt) and [`llms-full.txt`](https://fiscalclock.karthik.nz/llms-full.txt).

## Why you can check the results

- **Shared conformance vectors.** The vector files in [`conformance/`](conformance/README.md) are run by the test suite of every package. Expected results come from cited sources or from generators written independently of the library, never from the library's own output. CI regenerates the generated vectors and fails if they drift.
- **External oracles.** Week-based years are checked against Python's ISO 8601 week dates (`date.isocalendar()`) for every year from 1600 to 2399, and the NRF 4-5-4 definition against the 53-week years NRF publishes (2006, 2012, 2017 and 2023).
- **A second implementation.** A deliberately slow day-by-day reference implementation is compared with the core for every date from 1900 to 2200 across 960 generated definitions.
- **Property tests.** Periods tile their year without gaps or overlaps, nest correctly, and round-trip through `shift` and through `format` and `parse`; week-based years have 364 or 371 days and 71 long years in every 400.
- **Identical output in every language.** Every night and before each release, [CI](.github/workflows/ci.yml) runs all vectors through Rust and through the Python and npm packages on Linux, macOS and Windows, and requires the 14 raw outputs to match the Rust output byte for byte. A pull request that changes a file these jobs read compares fewer versions on the same three systems.
- **Reproducible verification.** Every date-arithmetic claim in the design documents is reproduced by a standard-library script in [`research/verification/`](research/verification/README.md), which CI reruns on every pull request that changes a file it reads.

## Project health

Tests and documentation: the documentation checks, test coverage and the Rust API documentation.

[![docs](https://github.com/Karthik-beta/fiscalclock/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/Karthik-beta/fiscalclock/actions/workflows/docs.yml)
[![Coverage](https://img.shields.io/codecov/c/github/Karthik-beta/fiscalclock/main?label=coverage)](https://codecov.io/gh/Karthik-beta/fiscalclock)
[![docs.rs](https://img.shields.io/docsrs/fiscalclock?label=docs.rs)](https://docs.rs/fiscalclock)

Security: OpenSSF assessments of security practices.

[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/Karthik-beta/fiscalclock/badge)](https://scorecard.dev/viewer/?uri=github.com/Karthik-beta/fiscalclock)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17766/badge)](https://www.bestpractices.dev/projects/17766)
[![OpenSSF Baseline](https://www.bestpractices.dev/projects/17766/baseline)](https://www.bestpractices.dev/projects/17766)

Supply chain: the build level of releases and the source code archive.

[![SLSA Build Level 3](https://img.shields.io/badge/SLSA-Build%20Level%203-blue)](RELEASING.md#3-what-runs-before-publishing)
[![Archived in Software Heritage](https://archive.softwareheritage.org/badge/origin/https://github.com/Karthik-beta/fiscalclock/)](https://archive.softwareheritage.org/browse/origin/?origin_url=https://github.com/Karthik-beta/fiscalclock)

Licensing: the licence, and whether every file states its own.

[![Licence: MIT OR Apache-2.0](https://img.shields.io/badge/licence-MIT%20OR%20Apache--2.0-blue)](#licence)
[![REUSE status](https://api.reuse.software/badge/github.com/Karthik-beta/fiscalclock)](https://api.reuse.software/info/github.com/Karthik-beta/fiscalclock)

Listing: the agent skill on skills.sh.

[![skills.sh](https://skills.sh/b/Karthik-beta/fiscalclock)](https://skills.sh/Karthik-beta/fiscalclock)

## Supply chain

- Releases are built and published only by the [release workflow](.github/workflows/release.yml), from a version tag on `main`. Each publish step needs the maintainer's approval in a protected GitHub environment.
- Before publishing, the workflow installs the built wheel and npm tarball on Linux, macOS and Windows and runs a smoke test.
- The [0.7.0 release](https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.7.0) includes build provenance attestations signed by `build.yml` for the wheels, source distribution, npm tarball, crates, CLI binaries, C packages, .NET package and Go package. The [independent release verification](https://github.com/Karthik-beta/fiscalclock/actions/runs/52694046609) checked the attestations and confirmed that the registry files matched the release files.
- Each release from 0.4.0-rc.2 includes `fiscalclock-<version>.sigstore.json`. See [Verify a release download](SECURITY.md#verify-a-release-download) for GitHub and local bundle verification.
- The [0.7.0 files on PyPI](https://pypi.org/project/fiscalclock/0.7.0/#files) and the npm tarball also have registry provenance (`npm view fiscalclock@0.7.0 dist.attestations`). The [independent release verification](https://github.com/Karthik-beta/fiscalclock/actions/runs/52694046609) checked both.
- The release workflow publishes to all three registries with trusted publishing: it authenticates with short-lived OIDC credentials, and the repository stores no registry tokens. Version 0.1.0 was published to crates.io and npm with API tokens, which were removed before 0.2.0 ([#35](https://github.com/Karthik-beta/fiscalclock/issues/35)).
- The core depends only on `serde`, `serde_json` and `sha2`, forbids `unsafe` code, and reads no clock, environment variable or global state.

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Documentation

- [Analysis](https://github.com/Karthik-beta/fiscalclock/wiki/Analysis): how fiscal calendars work and what exists today
- [PDR](https://github.com/Karthik-beta/fiscalclock/wiki/PDR): product design requirements
- [ADR index](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-Index): design decisions and their reasons
- [Roadmap](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap): phases and release gates
- [Evidence](https://github.com/Karthik-beta/fiscalclock/wiki/Evidence): the source or check behind every factual claim
- [Design system](https://github.com/Karthik-beta/fiscalclock/wiki/Design-System): the logo, colours, type and design tokens; the logo and icon files are in [`assets/brand/`](assets/brand/README.md)

## Out of scope

Holidays, business days, pay periods and sprints are out of scope. fiscalclock exposes periods as plain date intervals that other tools can build on.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), then pick a [good first issue](https://github.com/Karthik-beta/fiscalclock/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22). Real-world calendars with a cited source are especially welcome as conformance vectors. Questions go to [Discussions](https://github.com/Karthik-beta/fiscalclock/discussions).

## Licence

Licensed under either of [Apache License, Version 2.0](LICENSE-APACHE) or [MIT licence](LICENSE-MIT), at your option.

<!-- cspell:words srcset -->
