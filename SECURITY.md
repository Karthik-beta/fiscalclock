# Security policy

fiscalclock computes dates from data. A security problem here could be a crash or a hang on crafted input, unbounded memory use, a supply-chain compromise of a published package, or a wrong result that an attacker can trigger deliberately.

[ASSURANCE.md](ASSURANCE.md) gives the threat model, the trust boundaries and the evidence for each security claim.

## Supported versions

Security fixes go into the latest minor release only. As of 27 Dec 2026, the latest stable release is [0.5.0](https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.5.0).

| Version | Supported |
| --- | --- |
| Latest 0.x minor release | Yes |
| Older releases | No |

[GOVERNANCE.md](GOVERNANCE.md#versioning-and-support) gives the versioning, stability, minimum supported versions and deprecation policies.

## Verify a release download

For 0.5.0, download an attested artifact from the [release](https://github.com/Karthik-beta/fiscalclock/releases/tag/v0.5.0) and substitute its path for `<file>` in this command.

```sh
gh attestation verify <file> --repo Karthik-beta/fiscalclock \
  --signer-workflow Karthik-beta/fiscalclock/.github/workflows/build.yml
```

To verify against the downloaded Sigstore bundle, add `--bundle fiscalclock-0.5.0.sigstore.json`. [RELEASING.md](RELEASING.md#3-what-runs-before-publishing) documents how the attestations are signed and which signer to use for older releases.

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's [private vulnerability reporting](https://github.com/Karthik-beta/fiscalclock/security/advisories/new). Do not open a public issue, discussion or pull request.

Include:

- the affected package (Rust crate, Python package or npm package) and version;
- a calendar definition and inputs that reproduce the problem;
- what happens and what you expected.

You should receive an acknowledgement within seven days. Once a fix is ready, it is released and a security advisory is published that credits you, unless you ask not to be named.

Published advisories are listed at <https://github.com/Karthik-beta/fiscalclock/security/advisories>, and the fixing release's changelog entry links to its advisory.

## Handling security findings

The project's thresholds for findings from dependency scanning (Dependabot, the dependency review on pull requests, `cargo audit`) and from static analysis (CodeQL):

- **Blocked before merging.** A pull request may not add or update a dependency with a known vulnerability of moderate severity or higher (the `dependency-review` job in `ci.yml`), and may not introduce a CodeQL alert of high severity or higher, or a CodeQL error (the code scanning rule in the `main` ruleset).
- **Fixed or dismissed with a reason.** An open alert of high or critical severity is fixed within 30 days and a medium one within 90 days, or dismissed in GitHub with the reason it does not affect fiscalclock (for example, the vulnerable function is never called).
- **Not affected, recorded as VEX.** When a vulnerability in a dependency is dismissed because it does not affect fiscalclock, the same pull request or release adds a statement with status `not_affected` and its justification to an [OpenVEX](https://github.com/openvex/spec) document, `vex/fiscalclock.openvex.json` in this repository. As of 11 December 2026 no alert has been dismissed this way, so the document does not exist yet.
- **Before every release.** No release is tagged while an alert of high or critical severity is open without a recorded dismissal.
- **Licences.** A new dependency must be under a licence that allows distributing fiscalclock under MIT OR Apache-2.0; the maintainer checks this when agreeing to the dependency ([CONTRIBUTING.md](CONTRIBUTING.md#dependencies)).

## Secrets and credentials

- **No long-lived publishing credentials.** Releases publish to crates.io, PyPI and npm with trusted publishing, and to NuGet in the same way once the maintainer has set it up: each publish job gets a short-lived OIDC credential, and the repository stores no registry tokens ([RELEASING.md](RELEASING.md)).
- **As of 9 Dec 2026 the repository and its environments store no secrets.** Workflows use only the automatic `GITHUB_TOKEN`, with read-only default permissions.
- **If a secret is ever needed,** it is stored as a GitHub environment secret, scoped to the one job that needs it, named in this section, and rotated at least once a year and whenever someone with access to it leaves.
- **Never in git.** Secret scanning and push protection are on; a credential committed by mistake is revoked first, then removed.

## Scope

Wrong fiscal dates that are not caused deliberately are bugs, not vulnerabilities. Report them with the [bug report](https://github.com/Karthik-beta/fiscalclock/issues/new?template=bug_report.yml) or [wrong result](https://github.com/Karthik-beta/fiscalclock/issues/new?template=wrong_result.yml) forms.
