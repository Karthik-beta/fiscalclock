# Security policy

fiscalclock computes dates from data. A security problem here could be a crash or a hang on crafted input, unbounded memory use, a supply-chain compromise of a published package, or a wrong result that an attacker can trigger deliberately.

[ASSURANCE.md](ASSURANCE.md) gives the threat model, the trust boundaries and the evidence for each security claim.

## Supported versions

Security fixes go into the latest minor release only. As of 6 Dec 2026 the latest release is 0.3.0, released on 6 Dec 2026, so 0.2.0 and 0.1.0 receive no further fixes (see the [changelog](CHANGELOG.md)).

| Version | Supported |
| --- | --- |
| Latest 0.x minor release | Yes |
| Older releases | No |

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's [private vulnerability reporting](https://github.com/Karthik-beta/fiscalclock/security/advisories/new). Do not open a public issue, discussion or pull request.

Include:

- the affected package (Rust crate, Python package or npm package) and version;
- a calendar definition and inputs that reproduce the problem;
- what happens and what you expected.

You should receive an acknowledgement within seven days. Once a fix is ready, it is released and a security advisory is published that credits you, unless you ask not to be named.

Published advisories are listed at <https://github.com/Karthik-beta/fiscalclock/security/advisories>, and the fixing release's changelog entry links to its advisory.

## Scope

Wrong fiscal dates that are not caused deliberately are bugs, not vulnerabilities. Report them with the [bug report](https://github.com/Karthik-beta/fiscalclock/issues/new?template=bug_report.yml) or [wrong result](https://github.com/Karthik-beta/fiscalclock/issues/new?template=wrong_result.yml) forms.
