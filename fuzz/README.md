# Fuzzing

Coverage-guided fuzz targets for the definition parser, the label parser, the `parent`, `dimension` and `describe` operations, `infer`, the command line of the CLI and the MCP server, run with [cargo-fuzz](https://github.com/rust-fuzz/cargo-fuzz) and libFuzzer. Gate D on the [Roadmap](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap#phase-3-v03) asks for at least 24 CPU hours of fuzzing with no panic, hang or unbounded allocation; the [log](#cpu-hours-so-far) below counts them.

This crate is not part of the repository's Cargo workspace. It builds only with nightly Rust, and its dependency `libfuzzer-sys` is a dependency of this crate alone, not of `fiscalclock`.

## Targets

| Target | Input | What must hold |
| --- | --- | --- |
| `validate_json` | Any UTF-8 text, passed to `fiscalclock::json::validate` | No panic; the output is JSON, and an error result is a non-empty list of errors that each have a `code`, a `path` and a `message`. |
| `validate_structured` | A conformance vector's definition with one to eight fields replaced, added or removed, using the format's own field names and values | As above. A definition that validates also runs `locate`, `explain`, `period`, `format`, `shift`, `children`, `years`, `parse`, `overlapping`, `to_date`, `trailing` and `check` with arguments taken from the input, and each output must meet the same rule. |
| `parse_label` | A conformance vector's definition with arbitrary `year`, `quarter`, `period` and `week` templates and `century_pivot` | As above, including `parse` of an arbitrary label and `format` of a period. |
| `parent_dimension` | A valid conformance vector's definition, a period's level, year and index (in range, out of range or of the wrong type), and a date range that is usually a valid start and up to 800 days | The JSON API rule for `period`, `parent`, `dimension` and `dimension_csv`. A parent that both `period` and `parent` return contains its child, and a successful `dimension` or `dimension_csv` has one row per day of the range. |
| `cli_args` | Up to twelve command-line arguments for the `fiscalclock` command in [`cli/`](../cli/), most of them its own operation names, flags and values, with a conformance vector's definition as the definition file and generated text as the CSV file of `check` | No panic; exit code 0, 1 or 2. Exit 1 prints errors that meet the rule above, exit 2 prints a message on stderr and nothing on stdout, and exit 0 prints nothing on stderr. |
| `describe` | A conformance vector's definition with up to four fields replaced, added or removed | The JSON API rule, and a valid definition has a `description`. |
| `infer` | The input as argument text, and lists of year and quarter ends that are often a whole number of weeks apart | The JSON API rule. A result has at most 57 candidates, and the first is a valid definition. |
| `mcp` | Any UTF-8 text, passed to the MCP server in [`crates/mcp/`](../crates/mcp/) as a message, and as the `definition` in a call of each tool that takes one | No panic; every reply is one line of JSON-RPC 2.0. A tool error meets the rule above, and structured content equals the text beside it. |

libFuzzer itself reports a hang (`-timeout=10`, in seconds per input) and a runaway allocation (`-rss_limit_mb=2048`).

`seed_corpus.py` writes every `definition` in [`conformance/vectors/`](../conformance/vectors/) into `corpus/<target>/` as a seed, and for `mcp` also the messages of [`session.jsonl`](../crates/mcp/tests/session.jsonl). The corpus directory is not committed: the vectors are its source, and libFuzzer adds to it on every run.

## Run it

Install the dated nightly and cargo-fuzz once, with the versions that [`ci.yml`](../.github/workflows/ci.yml) pins (`FUZZ_NIGHTLY` and `CARGO_FUZZ_VERSION`):

```sh
rustup toolchain install nightly-2026-11-01 --profile minimal --component rustfmt,clippy
cargo +nightly-2026-11-01 install cargo-fuzz --version 0.13.2 --locked
```

Then, from the repository root:

```sh
python -I fuzz/seed_corpus.py
cd fuzz
cargo +nightly-2026-11-01 fuzz run validate_json corpus/validate_json -- -max_total_time=60 -timeout=10 -rss_limit_mb=2048
```

`python -I scripts/check.py fuzz` runs each target for a minute, one after another, after `fmt` and `clippy`. The `fuzz` job in CI does the same with one target per core at a time, for 90 seconds each.

On Windows, cargo-fuzz builds with the MSVC AddressSanitizer, so the folder holding `clang_rt.asan_dynamic-x86_64.dll` (in the Visual Studio build tools, under `VC/Tools/MSVC/<version>/bin/Hostx64/x64`) must be on `PATH`; without it the target exits with `STATUS_DLL_NOT_FOUND`. `--sanitizer none` does not help on Windows: the link then fails on the `__sancov_pcs` symbols. On 24 Nov 2026, a Windows run with AddressSanitizer managed 6 to 17 inputs per second, so long runs belong on Linux.

A crash, hang or out-of-memory input is saved in `artifacts/<target>/`. `cargo +nightly-2026-11-01 fuzz run <target> <file>` reproduces it. Each one becomes a regression test in `crates/core/tests/` and a fix, in the same pull request.

## Long runs

The [`fuzz` workflow](../.github/workflows/fuzz.yml) is started by hand (Actions, "fuzz", "Run workflow"). It runs each target with `-fork` on every core of one runner for the chosen number of minutes. Each job's summary gives a row with the cores, the seconds and the CPU hours (seconds × cores ÷ 3600). Copy the rows into the log below. Crashes and the grown corpus are uploaded as artifacts. The next run starts from that corpus and the seeds; once the artifact has expired ([90 days by default](https://docs.github.com/en/organizations/managing-organization-settings/configuring-the-retention-period-for-github-actions-artifacts-and-logs-in-your-organization), as of 23 Dec 2026), it starts from the seeds alone.

## CPU hours so far

CPU hours are wall-clock time multiplied by the number of fuzzing processes. Gate D needs 24 in total, across the targets, with nothing found. [Gate E](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap#phase-4-v04) also requires at least 8 per target on the release candidate.

| Date | Where | Target | Commit | Cores | Seconds | CPU hours | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 24 Nov 2026 | Windows 11, local | `validate_json` | issue #84 branch | 1 | 72 | 0.02 | Nothing found |
| 24 Nov 2026 | Windows 11, local | `validate_structured` | issue #84 branch | 1 | 61 | 0.02 | Nothing found |
| 24 Nov 2026 | Windows 11, local | `parse_label` | issue #84 branch | 1 | 61 | 0.02 | Nothing found |
| 24 Nov 2026 | [`fuzz.yml` run 45326630385](https://github.com/Karthik-beta/fiscalclock/actions/runs/45326630385) | `validate_json` | `aad5e8e` | 4 | 7238 | 8.04 | Nothing found |
| 24 Nov 2026 | [`fuzz.yml` run 45326630385](https://github.com/Karthik-beta/fiscalclock/actions/runs/45326630385) | `validate_structured` | `aad5e8e` | 4 | 7205 | 8.01 | Nothing found |
| 24 Nov 2026 | [`fuzz.yml` run 45326630385](https://github.com/Karthik-beta/fiscalclock/actions/runs/45326630385) | `parse_label` | `aad5e8e` | 4 | 7206 | 8.01 | Nothing found |
| 6 Dec 2026 | [`fuzz.yml` run 47606242978](https://github.com/Karthik-beta/fiscalclock/actions/runs/47606242978) | `validate_json` | `701bb73` | 4 | 7227 | 8.03 | Nothing found |
| 6 Dec 2026 | [`fuzz.yml` run 47606242978](https://github.com/Karthik-beta/fiscalclock/actions/runs/47606242978) | `validate_structured` | `701bb73` | 4 | 7204 | 8.00 | Nothing found |
| 6 Dec 2026 | [`fuzz.yml` run 47606242978](https://github.com/Karthik-beta/fiscalclock/actions/runs/47606242978) | `parse_label` | `701bb73` | 4 | 7240 | 8.04 | Nothing found |
| 19 Dec 2026 | [`fuzz.yml` run 50447413622](https://github.com/Karthik-beta/fiscalclock/actions/runs/50447413622/job/155657560456) | `validate_json` | `ca3bcd8` | 4 | 7531 | 8.37 | Nothing found |
| 19 Dec 2026 | [`fuzz.yml` run 50447413622](https://github.com/Karthik-beta/fiscalclock/actions/runs/50447413622/job/155657560229) | `validate_structured` | `ca3bcd8` | 4 | 7523 | 8.36 | Nothing found |
| 19 Dec 2026 | [`fuzz.yml` run 50447413622](https://github.com/Karthik-beta/fiscalclock/actions/runs/50447413622/job/155657560515) | `parse_label` | `ca3bcd8` | 4 | 7547 | 8.39 | Nothing found |
| 19 Dec 2026 | [`fuzz.yml` run 50447413622](https://github.com/Karthik-beta/fiscalclock/actions/runs/50447413622/job/155657560459) | `parent_dimension` | `ca3bcd8` | 4 | 7524 | 8.36 | Nothing found |
| 19 Dec 2026 | [`fuzz.yml` run 50447413622](https://github.com/Karthik-beta/fiscalclock/actions/runs/50447413622/job/155657560474) | `cli_args` | `ca3bcd8` | 4 | 7502 | 8.34 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729034) | `parse_label` | `8663176` | 4 | 7546 | 8.38 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729562) | `validate_structured` | `8663176` | 4 | 7558 | 8.40 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729593) | `parent_dimension` | `8663176` | 4 | 7520 | 8.36 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729627) | `cli_args` | `8663176` | 4 | 7563 | 8.40 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729632) | `infer` | `8663176` | 4 | 7529 | 8.37 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729776) | `mcp` | `8663176` | 4 | 7561 | 8.40 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414729844) | `describe` | `8663176` | 4 | 7518 | 8.35 | Nothing found |
| 23 Dec 2026 | [`fuzz.yml` run 51282916434](https://github.com/Karthik-beta/fiscalclock/actions/runs/51282916434/job/158414730100) | `validate_json` | `8663176` | 4 | 7537 | 8.37 | Nothing found |

The table totals 157.03 CPU hours as of 23 Dec 2026, rounded after summing the unrounded values. Run 47606242978 gives 24.07 over the 0.3.0 code (commit `701bb73`, with anchored subdivisions, special periods and eras), which meets Gate D. Run 50447413622 gives 41.81 over `v0.4.0-rc.3` (`ca3bcd8`) and meets Gate E's per-target and total requirements. Run 51282916434 gives 67.04, at least 8.35 per target, over commit `8663176`, which has the same files as [`a6e10a3`](https://github.com/Karthik-beta/fiscalclock/commit/a6e10a3e5e849e9bf079a08e040bc552360db422) on `main`, the 0.5 features.

The hosted rows use libFuzzer's own fuzzing time from each job's final `INFO: exiting: 0 time: …s` line and the `-fork=4` setting. Each job's last status line reports `oom/timeout/crash: 0/0/0`. The job summaries for the November and early December runs included about 30 seconds of build time. The later runs built before they started timing.

The first local runs timed out on an empty input. The cause was in the harness, not in fiscalclock: reading the 377 seed definitions on the first input took longer than the ten-second limit in the instrumented build, so the targets now read them in libFuzzer's `init` step.
