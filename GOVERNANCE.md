# Governance

This document explains who maintains fiscalclock, how decisions are made, and how the definition format and the API are versioned and kept stable.

## Maintainers

fiscalclock currently has one maintainer, [@Karthik-beta](https://github.com/Karthik-beta), who has final say on all decisions and on releases. The project would benefit from more maintainers. A regular contributor whose reviews have been consistently careful can be invited to become a maintainer; the invitation and the acceptance are recorded in a Discussions thread, and this file is updated in the same pull request that adds them to `.github/CODEOWNERS`.

Write access to this repository is given only to GitHub accounts with two-factor authentication turned on, and the maintainer's account uses it.

Access to sensitive resources, as of 29 Dec 2026: [@Karthik-beta](https://github.com/Karthik-beta) is the only person with administrator access to this repository (and so to private vulnerability reports and repository settings), the only reviewer of the `crates-io`, `pypi` and `npm` release environments, and the only owner of the `fiscalclock` packages on crates.io, PyPI and npm. The same person is the only administrator of [`fiscalclock-go`](https://github.com/Karthik-beta/fiscalclock-go), which holds the released Go package, and the only reviewer of its `release` environment. This list changes in the same pull request as any change to that access.

## Continuity

The maintainer's GitHub account has a designated [successor](https://docs.github.com/en/account-and-profile/setting-up-and-managing-your-personal-account-on-github/managing-access-to-your-personal-repositories/maintaining-ownership-continuity-of-your-personal-accounts-repositories), who can take over this repository if the maintainer is unable to continue. Releases to crates.io, PyPI and npm are published from the repository's release workflow through trusted publishing, with no personal registry tokens ([RELEASING.md](RELEASING.md)).

The arrangement has two known limits:

- GitHub hands a repository to a successor only after it sees a death certificate and waits 7 days, or an obituary and waits 21 days ([GitHub: access to repositories](https://docs.github.com/en/repositories/creating-and-managing-repositories/access-to-repositories)). It has no procedure for a maintainer who is alive but unable to continue.
- The trusted publishers on crates.io, PyPI and npm name the repository `Karthik-beta/fiscalclock`. A successor who transfers the repository to another account can triage issues and merge changes at once, but cannot publish under the existing package names until a registry owner updates those settings, and the maintainer is the only owner today.

Adding a second maintainer with admin access and registry ownership would remove both limits.

## How decisions are made

Design decisions are recorded as Architecture Decision Records (ADRs) on the [wiki](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-Index).

1. Anyone may propose an ADR. It starts with the status **Proposed**.
2. Each Proposed ADR has a thread in the [Design decisions](https://github.com/Karthik-beta/fiscalclock/discussions) category, where the options and trade-offs are discussed in the open.
3. The thread stays open for at least seven days, so that people in other time zones and with other calendars can respond. A maintainer may shorten this for a decision that blocks a security fix.
4. A maintainer then records the outcome in the ADR (**Accepted** or **Rejected**), with the reasoning and a link to the thread, and closes the thread with a summary.
5. An Accepted ADR is changed only by a new ADR that supersedes it. The old ADR keeps its text and gains a "Superseded by" link.

Decisions that need no ADR (bug fixes, documentation, tests, tooling) are made in issues and pull requests.

## Versioning and support

fiscalclock publishes three things that carry compatibility promises.

| Contract | Version | Promise |
| --- | --- | --- |
| Calendar definition format | `spec_version` (an integer, currently 1) | A definition that is valid for a given `spec_version` keeps the same meaning in every later library release. A change that would alter the meaning of a valid definition requires a new `spec_version`. New optional fields with no effect on existing definitions may be added within a version. |
| JSON outputs and error codes | API version (currently 1) | Keys, value types and error codes do not change within an API version. New keys may be added. Error `message` and `hint` text may change at any time. |
| Packages on crates.io, PyPI and npm | [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html) | All three packages share one version number and are released together from the same commit. |

Before 1.0.0, a minor release (0.x.0) may make breaking changes to the package APIs. Every breaking change is listed in `CHANGELOG.md` with migration notes. A change to the result of any operation for a valid input is treated as breaking even when it fixes a bug, and is announced in the changelog under its own heading.

From 1.0.0, breaking changes to package APIs require a major release, and the definition format and API version guarantees above become permanent.

### Stability before 1.0

- A breaking change to a package API is released only in a minor release (0.x.0). A patch release (0.x.y) fixes defects and adds nothing that breaks code written for 0.x.0.
- A pull request that breaks the Rust API on purpose marks its Conventional Commit title with `!` (for example `feat!:`). On every pull request that changes the core, the `semver` job in `ci.yml` runs [cargo-semver-checks](https://github.com/obi1kenobi/cargo-semver-checks) against the pull request's base commit, as a patch release whatever version Cargo.toml states, and fails on a break unless the title has `!`. Before publishing, the release workflow runs it against the latest release on crates.io and the version being released.
- The bindings' public types are checked by their consumer-side type checks ([ADR-0030](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0030-type-safe-public-api-in-every-package)); a change that makes a line of `typecheck/usage` stop type-checking is breaking.

### Minimum supported versions

The packages support Rust 1.85, CPython 3.10 and Node.js 22 and later ([ADR-0025](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0025-minimum-supported-versions)). CI builds and tests each of these floors on every change to the packages.

Raising a floor is a breaking change. It needs an ADR, is made only in a minor release (0.x.0) before 1.0, and is listed in the changelog with the reason.

### Deprecation

- Before an item of a package API is removed or changed incompatibly, it is deprecated in an earlier release where that is possible, and stays deprecated for at least one minor release.
- A deprecated item is marked in each language: `#[deprecated]` in Rust, a `DeprecationWarning` in Python, and a `@deprecated` tag in TypeScript, each naming the replacement.
- The changelog lists each deprecation under "Deprecated" in the release that makes it, and the removal under "Removed".
- An item is removed without a deprecation period only when keeping it would leave a security problem or a wrong result.

### Support

Security fixes go into the latest minor release only ([SECURITY.md](SECURITY.md#supported-versions)). A support policy for after 1.0 is part of the 1.0 work ([ADR-0039](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0039-interoperability-release-and-quality-track)).

## Releases

Releases are made from a tagged commit on `main` by the release workflow, which publishes to all three registries with build provenance. A release is made only when every check in the release's roadmap gate passes. The gates are listed on the [Roadmap](https://github.com/Karthik-beta/fiscalclock/wiki/Roadmap).

## Code of Conduct

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
