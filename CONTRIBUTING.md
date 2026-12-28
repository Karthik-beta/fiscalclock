# Contributing to fiscalclock

Thank you for helping. fiscalclock computes dates that people use in financial reports, so every change has to show its evidence. This guide explains how to propose a change, when a design record is needed, and how to contribute a real-world calendar.

## Before you start

- Questions go to [Discussions](https://github.com/Karthik-beta/fiscalclock/discussions), not issues. See [SUPPORT.md](SUPPORT.md).
- Read the [design requirements](https://github.com/Karthik-beta/fiscalclock/wiki/PDR) and the [decision records](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-Index). They are the source of truth for behaviour.
- Coding agents follow [AGENTS.md](AGENTS.md). Its rules apply to human contributors too.

## Your first contribution

- Pick an issue labelled [`good first issue`](https://github.com/Karthik-beta/fiscalclock/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22): each one can be done from the issue and its links alone. Issues labelled [`help wanted`](https://github.com/Karthik-beta/fiscalclock/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22help%20wanted%22) are larger.
- Comment on the issue to say you are taking it, so two people do not do the same work. Ask questions in the issue; there are no wrong ones.
- You do not need any of the tools installed. CI runs the checks that your change needs on your pull request, and a red check is not a problem: push a fix, or ask for help in the pull request. To find small mistakes sooner, you can run `python -I scripts/check.py --changed` before you push. It takes about a minute and skips the checks whose tools you do not have.
- A cited real-world calendar needs no Rust at all: see [Contributing a real-world calendar](#contributing-a-real-world-calendar-as-a-conformance-vector) below.

## How to propose a change

1. Search the open and closed [issues](https://github.com/Karthik-beta/fiscalclock/issues) for duplicates.
2. Open an issue with the matching form. Describe the problem before the solution.
3. If the change needs a decision record (see below), say so in the issue. A maintainer adds `status: needs-adr`.
4. Wait for `status: ready` before starting large work, so effort is not wasted on a direction that will be declined.
5. Open a pull request that links the issue, and answer the template's four questions.

## When a decision record (ADR) is required

Write an ADR when a change:

- adds, removes or changes the meaning of a field in the calendar definition format;
- changes the result of any operation for an input that was previously valid;
- adds a public operation, error code or output field;
- adds a dependency to the Rust core, or changes the toolchain or supported versions of a published package;
- changes the project's scope, licence or governance.

To write one, copy the format of an existing ADR on the wiki (MADR: context, decision drivers, considered options with honest pros and cons, decision, consequences, status, links). Give it the next free number and the status **Proposed**, open a thread in the [Design decisions](https://github.com/Karthik-beta/fiscalclock/discussions) category, and link the two. [GOVERNANCE.md](GOVERNANCE.md) explains how a Proposed ADR becomes Accepted.

## Contributing a real-world calendar as a conformance vector

A real company's or government's calendar is the most valuable contribution. It becomes a permanent regression test. Each submission needs four things.

1. **The definition.** A calendar definition in the [spec version 1 format](spec/definition-v1.md).
2. **A verbatim citation with a link.** The exact sentence from a primary source that states the calendar rule: an annual or quarterly filing, a statute, or an official publication. Copy it character for character; do not paraphrase. Link to the document itself, not to a summary of it.
3. **Expected results.** Period start and end dates that the source reports, for example the "period ended" dates on several quarterly filings. Prefer dates the source states over dates you computed.
4. **How you checked them.** Say which documents you compared and on what date. If you computed any expected value, say how.

Add the vector as a function in `conformance/generators/spec_cited_vectors.py` (copy `kroger_vector()`), type the expected values in from the source, list it in `cited_vectors()`, and run `python -I conformance/generators/generate.py` to write the file under `conformance/vectors/cited/`. Run `python -I conformance/generators/cases.py` to regenerate the shared conformance stream. The [vector format](conformance/README.md) describes the file and the [generators README](conformance/generators/README.md) the scripts. Do not hand-write a JSON file there: the generator deletes any file it did not produce, and `check.py` fails CI on one. Or open a [Wrong result for a real calendar](https://github.com/Karthik-beta/fiscalclock/issues/new?template=wrong_result.yml) issue if you are not ready to write the generator code. Use the filing's own period dates, not SEC EDGAR "frames", which align facts to calendar periods and can mix different reporting dates in one frame.

## Run the checks

[AGENTS.md](AGENTS.md#build-test-and-lint) lists the tools to install and the checks CI runs. `python -I scripts/check.py` runs every check and prints one PASS or FAIL line per command; `python -I scripts/check.py rust python` runs only the named groups, and `--changed` only what your change needs. CI runs those your change needs on your pull request, so running them first is optional.

## Flaky tests

A test is flaky when it fails and passes on the same commit. If a check on your pull request fails in a test that you did not touch, look for it in the [Flaky tests issue](https://github.com/Karthik-beta/fiscalclock/issues?q=is%3Aissue+is%3Aopen+in%3Atitle+%22Flaky+tests%22), which a weekly workflow writes. [AGENTS.md](AGENTS.md#when-ci-fails) says how a flaky test is fixed.

## Automated review

[CodeRabbit](https://www.coderabbit.ai/) also reviews pull requests, on its free plan for open-source projects. Its settings are in [`.coderabbit.yaml`](.coderabbit.yaml). Its comments are suggestions: the maintainer's review and CI decide whether a pull request merges.

- As of 4 Nov 2026, CodeRabbit's [plans page](https://docs.coderabbit.ai/management/plans) says it reviews public repositories with fewer than 10 stars only when asked. If no review appears, comment `@coderabbitai review` on the pull request when it is ready.
- `.coderabbit.yaml` turns off incremental reviews, so automatic reviews cover only the first push to a pull request, not later pushes. Comment `@coderabbitai review` again when you want a fresh review.
- As of 4 Nov 2026, the same plans page lists the open-source plan at 1 to 10 pull request reviews per hour, depending on the repository's stars, and the [rate limits page](https://docs.coderabbit.ai/management/rate-limits) says each push counts as one review. Push finished work in one go, and comment `@coderabbitai rate limit` to see when the next review is available.

## Code review

Every change reaches `main` through a pull request. The `main` ruleset requires the `ci-passed` check, an up-to-date branch, resolved review threads and one approving review, given after the last push by somebody other than the person who pushed. Until the project has a second maintainer, the maintainer merges with the administrator bypass ([GOVERNANCE.md](GOVERNANCE.md#maintainers)).

A reviewer checks that:

1. the change follows the design rules in [AGENTS.md](AGENTS.md#design-rules), and a change that needs an ADR links an accepted one;
2. behaviour changes come with conformance vectors from a cited source or an independent generator, and no existing expected result changed without a linked issue;
3. every factual claim follows the evidence rules below;
4. new code has tests, adds no dependency to `crates/core` without the maintainer's agreement, adds no `unsafe` code outside the C boundary in `crates/ffi`, and handles every error with a coded error rather than a panic;
5. documentation and the changelog fragments match the change;
6. every new source file starts with the copyright and SPDX licence lines that `scripts/check_headers.py` checks.

A pull request is acceptable when CI passes, every review thread is resolved, the reviewer can explain the change, and the template's questions are answered.

## Dependencies

How the project selects, obtains and tracks what it depends on:

- **Selecting.** The core crate depends only on `serde`, `serde_json` and `sha2`. Adding a dependency to `crates/core` needs the maintainer's agreement in the issue or pull request first ([AGENTS.md](AGENTS.md#design-rules)). The bindings depend on what their toolchains need (PyO3, wasm-bindgen, TypeScript); prefer the standard library, and explain any new dependency in the pull request.
- **Obtaining.** Every ecosystem has a committed lock file, and builds use it: `cargo ... --locked`, `npm ci`, and `pip install --require-hashes` from `.github/requirements/`. GitHub Actions are pinned to full commit SHAs. `scripts/check_scores.py` fails a pull request that adds an unpinned install or action.
- **Tracking.** [Dependabot](.github/dependabot.yml) opens version updates for GitHub Actions, Cargo and npm, and security updates when an advisory affects a dependency. OpenSSF Scorecard's Vulnerabilities check looks for known vulnerabilities each week. The hash-locked tool requirements in `.github/requirements/` are updated by hand with the command in each file's header.

## Evidence rules

These apply to code, documentation, tests and issue text.

1. Every factual claim has a source link or a reproducible check. A claim with neither is removed or rewritten as an open question.
2. Time-sensitive facts (versions, release status, download counts) are written with "as of <date>" and a link.
3. Quotations are verbatim and checked against the source. If you cannot confirm a quote, paraphrase it and say so.
4. Keep facts, decisions and proposals apart. Mark illustrative or unverified material as such wherever it appears.
5. No marketing language. Comparisons are narrow and defensible: "no open, data-defined engine shared across Rust, Python and JavaScript", never "no library does this".
6. Every link must resolve. CI checks links in Markdown files.

## Correctness rules

- Every behaviour change lands with conformance vectors whose expected results come from a cited source or an independent generator, never from fiscalclock's own output.
- Never change an expected result in a vector without a linked issue that explains why.
- The slow reference implementation stays slow and obvious. Optimise the core, not the reference.

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`, `refactor:`, `perf:`. Mark breaking changes with `!` and a `BREAKING CHANGE:` footer.
- Keep each commit and pull request to one logical change.
- Do not add AI or model attribution lines, such as "Co-Authored-By" for a tool or "Generated with …", to commits or files. Disclose AI use in the pull request or issue instead, as the next section describes.
- Pull requests are squash-merged. The pull request title becomes the commit message, so write it as a Conventional Commit.
- For any user-visible change, add a changelog fragment to [`changelog.d/`](changelog.d/README.md) instead of editing `CHANGELOG.md`, so pull requests do not conflict over it.

## Using AI tools

You may use AI tools to help with any contribution. Two rules apply.

1. **Disclose it.** Fill in the "AI assistance" section of the pull request template: say which parts an AI tool wrote or changed, or write "None". An issue or discussion written with AI help ends with one sentence saying so.
2. **A person stays responsible.** Review the change before you submit it, so that you can explain what it does and where its evidence comes from. Check expected values in vectors and quotations against the source yourself; never take them from an AI tool's output. If you are unsure about a question in review, say so, and we will work it out together.

## Out of scope

fiscalclock answers fiscal-calendar questions only. These are out of scope and will be declined:

- holidays and holiday calendars;
- business days and working hours;
- pay periods and payroll calendars;
- sprints and other project-management cycles.

Periods are exposed as plain date intervals so that other libraries can build these on top.

## Licence

By contributing, you agree that your contribution is dual-licensed under the [MIT](LICENSE-MIT) and [Apache-2.0](LICENSE-APACHE) licences, as described in the Apache-2.0 licence, section 5.
