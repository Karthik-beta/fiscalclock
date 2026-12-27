# Assurance case

This document argues why fiscalclock meets the security expectations in [SECURITY.md](SECURITY.md). It states the threat model, the trust boundaries, the secure design principles the code follows, and how common implementation weaknesses are countered, with a pointer to the evidence for each claim. It describes `main` as of 8 Dec 2026; a claim that stops being true is a bug.

## What fiscalclock must guarantee

fiscalclock is a library. It takes a calendar definition (JSON), dates, labels and arguments from its caller and returns fiscal periods, labels and errors. It does no I/O, opens no network connections, reads no clock, environment variable or global state, and handles no credentials (design rules 3 and 6 in [AGENTS.md](AGENTS.md#design-rules)).

So the security requirements are:

1. **Availability.** No input makes a call panic, hang, recurse without bound or allocate without bound. Every failure is an error object with a code from [spec/api-v1.md](spec/api-v1.md).
2. **Integrity of results.** A valid input gives the result the specification defines, the same in Rust, Python and JavaScript; an input with more than one reading is an error, never a guess.
3. **Integrity of the packages.** What users install from crates.io, PyPI and npm is what this repository's reviewed source built.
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
2. **The bindings.** The Python and JavaScript bindings convert host-language values to the core's JSON API and return its JSON unchanged (design rule 9). Python's `locate_arrow` instead passes a column of dates to the typed API and returns its results as Arrow data. They hold no calendar logic, so they cannot bypass validation. They reject timestamps and other non-civil date types with `TIMESTAMP_REJECTED` (design rule 4).
3. **The build and release pipeline.** Source on `main` → GitHub Actions → crates.io, PyPI, npm and GitHub releases. Only reviewed, CI-passing commits reach `main`, and only the maintainer can create release tags.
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
| Memory safety (CWE-119 family) | The core is safe Rust only. The C ABI, `crates/ffi`, uses `unsafe` only to read the pointers it is given and to free what it returned; each use states why it is sound. The Python binding uses `unsafe` only in `bindings/python/src/arrow.rs`, which reads one Arrow column that another library exports and exports one table; it trusts the pointers and lengths of that column, as the Arrow C data interface requires. | `#![forbid(unsafe_code)]` in [crates/core/src/lib.rs](crates/core/src/lib.rs); the boundary tests in `crates/ffi/src/lib.rs`; `#![deny(unsafe_code)]` in `bindings/python/src/lib.rs` and the tests in `bindings/python/tests/arrow/`. |
| Uncontrolled recursion (CWE-674) | The label parser matches templates without recursion. | [#74](https://github.com/Karthik-beta/fiscalclock/pull/74); fuzz target `parse_label`. |
| Uncontrolled resource consumption (CWE-400) | Bounded inputs: offsets within ±1,000,000,000, `years` at most 10,000 years, a date dimension at most 146,097 days and 128 MiB of label text; at most 32 naming schemes, and 256 characters per label template or era text; dates end at 9999-12-31. | `OFFSET_LIMIT`, `MAX_SCHEMES` and `MAX_TEXT_CHARS` in [definition.rs](crates/core/src/definition.rs); `MAX_YEARS`, `MAX_DIMENSION_DAYS` and `MAX_LABEL_BYTES` in [calendar.rs](crates/core/src/calendar.rs); `INVALID_ARGUMENT` rows in [spec/api-v1.md](spec/api-v1.md). |
| Integer overflow (CWE-190) | Inputs too large for the internal types return `OUT_OF_RANGE` or `PERIOD_NOT_FOUND` instead of wrapping. | [#44](https://github.com/Karthik-beta/fiscalclock/pull/44) (shifting by `i64::MIN`); unit and property tests in `crates/core/tests/`. |
| Panics on unexpected input (CWE-248) | Design rule 7: no code path panics. Coverage-guided fuzzing checks it. | 48.19 CPU hours over three targets with nothing found as of 6 Dec 2026 ([fuzz/README.md](fuzz/README.md#cpu-hours-so-far)). |
| Improper input validation (CWE-20) | Validation accepts only what [spec/definition-v1.md](spec/definition-v1.md) defines and rejects the rest with closed error codes; Python rejects lone surrogates and every value it cannot represent with a coded error. | [#72](https://github.com/Karthik-beta/fiscalclock/pull/72), [#46](https://github.com/Karthik-beta/fiscalclock/pull/46); conformance vectors in [conformance/vectors/](conformance/vectors/). |
| Wrong results (integrity) | Expected values come from cited filings or independent generators, never from fiscalclock; a slow day-by-day reference implementation is compared with the core. | [AGENTS.md](AGENTS.md#correctness-workflow); [conformance/generators/](conformance/generators/). |
| Cross-site scripting on the website (CWE-79) | A Content-Security-Policy with script hashes on every page; playground URL handling hardened. | [website/vercel.json](website/vercel.json), [website/scripts/csp-hashes.mjs](website/scripts/csp-hashes.mjs); [#75](https://github.com/Karthik-beta/fiscalclock/pull/75). |
| Vulnerable dependencies (CWE-1395) | Dependabot version and security updates; OpenSSF Scorecard's vulnerability check; lock files for every ecosystem. | [.github/dependabot.yml](.github/dependabot.yml); [#131](https://github.com/Karthik-beta/fiscalclock/pull/131). |
| Supply-chain tampering (CWE-494) | Actions pinned by commit SHA and CI pip installs pinned by hash; CodeQL and zizmor on every pull request; required reviews and the `ci-passed` check on `main`; tag rules so only the maintainer creates release tags and tags cannot move; trusted publishing with no stored registry tokens; a Sigstore-signed build provenance attestation for every release file; the crate rebuilt and compared byte for byte before publishing; immutable releases. | [.github/workflows/](.github/workflows/); [RELEASING.md](RELEASING.md); [README.md](README.md#why-you-can-check-the-results). |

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
