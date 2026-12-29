# Releasing fiscalclock

Only the maintainer releases. One tag publishes the same version to crates.io (the library `fiscalclock` and the command-line interface `fiscalclock-cli`), PyPI and npm from one commit on `main`, then creates the GitHub release with the CLI's prebuilt binaries, the C packages and the .NET package. It also publishes the .NET package to NuGet, once the maintainer has done the [one-time setup](#set-up-nuget-once). [`.github/workflows/release.yml`](.github/workflows/release.yml) does the work. This page lists the steps, what each gate checks, and what to do when a step fails.

## 1. Prepare the release pull request

1. Set the new version in the package files: the six `Cargo.toml` manifests (`crates/core`, `crates/ffi`, `crates/mcp`, `bindings/python`, `bindings/js`, `cli`), `bindings/python/pyproject.toml`, `bindings/python/python/fiscalclock/__init__.py`, `bindings/js/package.json`, `bindings/js/package-lock.json`, `bindings/dotnet/src/Fiscalclock.csproj`, both versions in `server.json`, `version` and `date-released` in `CITATION.cff`, and the `fiscalclock` and `fiscalclock-mcp` dependency pins in the manifests of the C ABI, the MCP server, the two bindings and the CLI. `python -I scripts/check_versions.py` prints them first and fails until they all agree, and when `release.yml` passes it the tag, until they also agree with the tag. Leave the tool pins (the minimum supported Rust version, maturin, wasm-bindgen, cbindgen, pandas, duckdb, pyarrow, jsonschema, yamllint, check-jsonschema, zizmor) and the website's `fiscalclock` pins alone. The script checks only that each of those groups agrees within itself, and the website pins move after the release (see "After the release").
2. Run `python -I scripts/changelog.py release x.y.z YYYY-MM-DD`. It moves the entries under "Unreleased" in `CHANGELOG.md` and every fragment in [`changelog.d/`](changelog.d/README.md) into a new `## [x.y.z] - YYYY-MM-DD` section, leaves the "Unreleased" heading empty, updates the `[Unreleased]` and `[x.y.z]` links at the bottom, and deletes the fragments. Read the section it wrote before committing. The release notes are this section, read by `scripts/release_notes.py`.
3. Run `python -I scripts/check.py --changed`, and merge the pull request when CI is green. CI runs the builds, tests and proofs that the command leaves to it.

A pull request that changes how the packages are built (the manifests, `Cargo.lock`, `scripts/smoke.*`, the packaging files in `crates/ffi`, the .NET package's sources, the files of the Go package, `release.yml` or `build.yml`) also runs the release workflow as a dry run. It builds every wheel, the sdist, the crates, the npm tarball, the CLI binaries, the C packages, the .NET package and the Go package, and runs the smoke tests on them.

## 2. Tag the merge commit

A release needs a green **full run** of `ci` on the merge commit: every job on every platform and version. Pull requests and pushes to `main` run fewer ([`scripts/ci_results.py`](scripts/ci_results.py)). Only the nightly run and a manual run are full, so start one as soon as the pull request is merged:

```sh
gh workflow run ci.yml --ref main
gh run list --workflow ci.yml --event workflow_dispatch --limit 1 --json headSha,status,conclusion
```

The second command must show the merge commit. If another commit reached `main` first, push the tag and start the run on the tag instead, as below. Wait until the full run and `docs` have passed, then push a tag for the merge commit.

```sh
VERSION=0.2.0 # example: use the version from step 1
git switch main && git pull
git tag "v$VERSION"
git push origin "v$VERSION"
```

Before anything is published, the `check` job confirms these:

- every manifest states the tagged version;
- the tagged commit is on `main`;
- `CHANGELOG.md` has a section for the version;
- `docs` has a successful run for the tagged commit, and `ci` a successful full run (nightly or manual).

If the last check fails because CI is still running, wait for it to finish, then re-run the failed job. If the commit has no full run, start one on the tag (`gh workflow run ci.yml --ref "v$VERSION"`). If `docs` was cancelled because a newer commit reached `main` first, re-run that cancelled run (`gh run rerun <run-id>`). A re-run "will also use the same GITHUB_SHA (commit SHA) and GITHUB_REF (git ref) of the original event that triggered the workflow run" ([GitHub: re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)), so it tests the tagged commit. For a `workflow_dispatch` run, `GITHUB_REF` is the "Branch or tag that received dispatch" and `GITHUB_SHA` is the "Last commit on the GITHUB_REF branch or tag" ([GitHub: events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)). `--ref` takes a "Branch or tag name" ([`gh workflow run`](https://cli.github.com/manual/gh_workflow_run)), so `--ref "v$VERSION"` tests the tagged commit, while `--ref main` would test `main`'s latest commit instead.

## 3. What runs before publishing

- The two crates are packaged and verified together, so `fiscalclock-cli` builds against this commit's core. The command-line interface is built for Linux x86_64 and arm64 (static, musl), macOS arm64 and Windows x86_64; each binary runs `--version`, `validate` and a `dimension` export on its own runner, and gets a CycloneDX SBOM (`fiscalclock-cli-<version>-<target>.cdx.json`). The Python wheels (seven platforms, each with a stable-ABI and a free-threaded wheel), the sdist and the npm tarball are built.
- The C package ([`crates/ffi`](crates/ffi/README.md)) is built for Linux x86_64 and arm64 (glibc), macOS arm64 and Windows x86_64 as `fiscalclock-c-<version>-<target>.zip`: the header, the shared and static library, the README and the licences. On each platform, C programs are compiled against the unpacked zip and replay the conformance cases. Each package gets a CycloneDX SBOM, as the CLI binaries do.
- The .NET package ([`bindings/dotnet`](bindings/dotnet/README.md)) is one file, `Fiscalclock.<version>.nupkg`, with the native libraries of the four platforms that the C package has. The Linux and macOS libraries are the ones in the C packages, so the C packages' SBOMs list what they contain. The Windows library is built again with the C runtime linked in: the C package's DLL needs `VCRUNTIME140.dll`, which only the Visual C++ runtime installs. The job fails if the Windows library still needs that DLL, or if a Linux library needs a glibc newer than 2.34, the version in the package's README.
- The Go package ([`bindings/go`](bindings/go/README.md)) is new in 0.7 ([ADR-0059](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0059-go-package)). [`bindings/go/package.sh`](bindings/go/package.sh) translates the core to Go and writes `fiscalclock-go-<version>.tar.gz` with the package, the translation and the licences, including wasm2go's. It gets one CycloneDX SBOM, `fiscalclock-go-<version>.cdx.json`, of the Rust crates compiled into the WebAssembly that is translated. The job unpacks the file, runs `go vet` and the package's example without cgo, replays every conformance case on the unpacked module and compares the output with Rust's byte for byte, then builds the file a second time. The file is attested with the others and attached to the GitHub release; this repository publishes it to no registry.
- [cargo-semver-checks](https://github.com/obi1kenobi/cargo-semver-checks) compares the Rust crate's public API with the latest release on crates.io and fails if the change needs a larger version bump than `Cargo.toml` states. Under 0.x a breaking change needs a minor bump (for example 0.3.0 to 0.4.0). It checks only the Rust API; the Python and npm APIs and the JSON results are covered by the type checks and the conformance vectors.
- Every wheel, the sdist, the npm tarball, each CLI binary, each C package, the .NET package and the Go package are built twice, the second time from an empty target folder, and the two builds must be identical byte for byte. See [Reproducing a release](#reproducing-a-release).
- npm checks the tarball with `npm publish --dry-run`, using the same path that the publish step uses.
- [`scripts/check_packages.py`](scripts/check_packages.py) compares every file in the crates, wheels, sdist, npm tarball, .NET package and Go package with the lists in that script, and each package's README with the one in the repository. A missing, empty or unexpected file, a README that differs, or a Go package with another version in its name than the crate, stops the release before anything is signed or published. A change that adds or removes a packaged file updates the lists.
- The smoke tests install the built files and run `scripts/smoke.py` and `scripts/smoke.mjs` on Linux x86_64 and arm64, macOS arm64 and x86_64, and Windows. The tests cover the abi3 wheels on CPython 3.10, the free-threaded wheels on CPython 3.14t, the abi3 musllinux wheels on Alpine Linux, the sdist built from source on Linux x86_64, and the npm tarball on Node.js 22. The .NET package runs its whole test suite and the conformance cases on the four platforms that it supports.
- Every file gets a build provenance attestation, and its Sigstore-signed bundle is attached to the GitHub release as `fiscalclock-<version>.sigstore.json`.
- The build, the smoke tests and the attestation run in the reusable workflow [`.github/workflows/build.yml`](.github/workflows/build.yml), which `release.yml` calls. The attestation names `build.yml` as its signer, and the job that signs runs only the steps in that file, which the calling workflow cannot change: GitHub's route to [SLSA v1.0 Build Level 3](https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations/using-artifact-attestations-and-reusable-workflows-to-achieve-slsa-v1-build-level-3). For files from releases built this way, `gh attestation verify <file> --repo Karthik-beta/fiscalclock --signer-workflow Karthik-beta/fiscalclock/.github/workflows/build.yml` also checks the signer; releases up to 0.3.0 were signed by `release.yml`.

## 4. Approve the publish jobs

Each registry has its own GitHub environment (`crates-io`, `pypi`, `npm`) that accepts only `v*` tags and waits for the maintainer's approval. All three use trusted publishing, so the repository stores no registry tokens. Before it publishes, the crates.io job installs the Rust version that packaged the crates, packages them again, and checks that both files are identical to the attested ones. It publishes `fiscalclock` and then `fiscalclock-cli` in one `cargo publish` command.

The fourth job, `publish-nuget`, uses the environment `nuget` in the same way. It is separate on purpose:

- It is skipped while the repository variable `NUGET_USER` is empty, so nothing about NuGet can stop a release before the setup below is done.
- `github-release` does not wait for it. If it fails or waits for approval, the other registries and the GitHub release still complete.
- The .NET package is built, tested and attested in every release, and attached to the GitHub release. If building it fails, the release stops before anything is published, as for every other package.

When crates.io, PyPI and npm have published, the `github-release` job creates the GitHub release with the changelog section and every built file.

### Set up NuGet once

Do these steps in this order: the variable in step 3 turns publishing on. If the environment did not exist yet, the job would create it without protection: "Running a workflow that references an environment that does not exist will create an environment with the referenced name", and it "will not have any protection rules or secrets configured" ([GitHub: managing environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)).

1. **nuget.org.** [Create an account](https://learn.microsoft.com/en-us/nuget/nuget-org/individual-accounts) or sign in; it needs two-factor authentication. Click your username, choose **Trusted Publishing**, open **Create** and fill in the form. The steps are from [Microsoft's guide](https://learn.microsoft.com/en-us/nuget/nuget-org/trusted-publishing), and the other field names from the [page's source](https://github.com/NuGet/NuGetGallery/blob/main/src/NuGetGallery/Views/Users/TrustedPublishing.cshtml), both read on 27 Dec 2026.

   | Field | Value |
   | --- | --- |
   | Policy Name | `fiscalclock releases` (any name) |
   | Package Owner | your own username |
   | CI/CD Provider | GitHub |
   | Repository Owner | `Karthik-beta` |
   | Repository | `fiscalclock` |
   | Workflow File | `release.yml`, the file that has the publish job, not `build.yml` |
   | Environment | `nuget` |
   | Select Scopes | Push, with "Push new packages and package versions", because the first release creates the package |
   | Glob Patterns and Packages | `Fiscalclock` |

   If the policy says that it is active for only 7 days, publish within that time or activate it again. Microsoft says that this "usually happens with private GitHub repos".
2. **GitHub environment.** In the repository, open **Settings**, **Environments**, **New environment**, and name it `nuget`. Select **Required reviewers** and add yourself. Under **Deployment branches and tags** choose **Selected branches and tags**, and add a rule of type **Tag** with the pattern `v*`. The other three environments have the same rules. Add no secret.
3. **GitHub variable.** Open **Settings**, **Secrets and variables**, **Actions**, the **Variables** tab, **New repository variable**. The name is `NUGET_USER`, and the value is your nuget.org username, not your email address.
4. After the first publish, add NuGet to the lists of environments and packages in [GOVERNANCE.md](GOVERNANCE.md).

The first release after the setup creates the package. To publish an earlier version that has a `.nupkg` on its GitHub release, upload that file on nuget.org by hand.

### Publish the Go package

Go has no registry to upload to: `go get` reads a tagged commit. The second repository, `fiscalclock-go`, holds only released copies ([ADR-0059](https://github.com/Karthik-beta/fiscalclock/wiki/ADR-0059-go-package)). As of 29 Dec 2026 it does not exist.

1. **Before the tag.** The package's README is part of the attested file, so the release pull request replaces "The package is not published yet" in [`bindings/go/README.md`](bindings/go/README.md) with the `go get` command.
2. **After the GitHub release exists.** In `fiscalclock-go`, open **Actions**, **publish**, **Run workflow**, enter the version without the `v`, and approve the job. It downloads `fiscalclock-go-<version>.tar.gz` from the release, checks its attestation, tests it, commits it and pushes the tag `v<version>`.
3. **Check it** from an empty folder: `go mod init example.com/check`, then `go get github.com/Karthik-beta/fiscalclock-go@v<version>`.

Never move or delete a tag there: Go's checksum database keeps the first content that it saw for a version ([Go Modules Reference](https://go.dev/ref/mod#checksum-database)). Fix a faulty version with a new one.

## Release candidates

A minor release starts with a release candidate, which users install only when they ask for it. 0.4.0 is the first ([issue #181](https://github.com/Karthik-beta/fiscalclock/issues/181)).

1. **Version.** Follow steps 1 to 4 with the version `0.4.0-rc.1` (the next candidate is `-rc.2`). Python writes it `0.4.0rc1` in `bindings/python/pyproject.toml` and `__init__.py` ([PEP 440](https://peps.python.org/pep-0440/#pre-releases)); everywhere else it is `0.4.0-rc.1` ([SemVer](https://semver.org/spec/v2.0.0.html#spec-item-9)). `scripts/check_versions.py` reads the Python spelling as the SemVer one, and maturin writes the wheel files as `0.4.0rc1`.
2. **Changelog.** The pull request runs `python -I scripts/changelog.py release 0.4.0-rc.1 YYYY-MM-DD`, which writes the `## [0.4.0-rc.1]` section that becomes the release notes. A later candidate does the same with its own version, so its section holds only what changed since.
3. **What the tag does differently.** A tag with a hyphen publishes to npm under the `next` dist-tag instead of `latest`, so `npm install fiscalclock` still installs the last release; `npm install fiscalclock@next` installs the candidate. The GitHub release is marked as a pre-release and not as the latest release. crates.io and PyPI need nothing extra: Cargo and pip skip pre-releases unless the requirement names one or `--pre` is given ([Cargo book](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html#pre-releases), [pip](https://pip.pypa.io/en/stable/cli/pip_install/#pre-release-versions)). NuGet too treats any version with a hyphen as a pre-release ([NuGet: package versioning](https://learn.microsoft.com/en-us/nuget/concepts/package-versioning#pre-release-versions)), and `dotnet add package` installs one only with `--prerelease` or an exact `--version`.
4. **Before the final release.** Install the candidate from all three registries and run the checks in issue #181: the smoke tests through each user path, `gh attestation verify --signer-workflow Karthik-beta/fiscalclock/.github/workflows/build.yml` on every file, and the registries' provenance pages. Leave at least 7 days before the final tag for the fuzzing hours and the mutation run on the candidate.
5. **Final release.** A pull request sets the version to `0.4.0` and joins the candidates' changelog sections, and any fragments added since, into one `## [0.4.0]` section. Tag it as in step 2.

Run the [verify-release workflow](.github/workflows/verify-release.yml) with the published tag to check the build attestations, the registry files and provenance, and the package smoke tests in GitHub Actions. It checks NuGet when `NUGET_USER` is set and the release has a `.nupkg`. nuget.org signs every package ([NuGet: signed packages](https://learn.microsoft.com/en-us/nuget/reference/signed-packages-reference)), so its copy is not byte for byte the attested file: the workflow checks that every file inside is identical except the added `.signature.p7s`. Run it for the candidate and again after publishing the final tag.

The website keeps running the last release until the final release (see "After the release").

## If a publish job fails

As of 4 Nov 2026, none of the three registries accepts a version again once it has been published or used, so do not delete the tag and push it again:

- crates.io: "a publish is generally permanent. The version can never be overwritten, and the code cannot be deleted." ([Cargo book, Publishing on crates.io](https://doc.rust-lang.org/cargo/reference/publishing.html)).
- PyPI: "PyPI does not allow for a filename to be reused, even once a project has been deleted and recreated." ([PyPI troubleshooting](https://docs.pypi.org/publishing/troubleshooting/)).
- npm: "Once package@version has been used, you can never use it again." ([npm unpublish policy](https://docs.npmjs.com/policies/unpublish/)).

On NuGet, too, a published version stays: "nuget.org does not support permanent deletion of packages" ([NuGet: deleting packages](https://learn.microsoft.com/en-us/nuget/nuget-org/policies/deleting-packages)).

To recover:

- Find the cause in the failed job's log, then re-run only the failed jobs from the run page or with `gh run rerun <run-id> --failed` ([GitHub: re-running workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)). GitHub re-runs "all of the failed jobs and their dependent jobs" ([REST API: re-run failed jobs](https://docs.github.com/en/rest/actions/workflow-runs#re-run-failed-jobs-from-a-workflow-run)), so a publish job that already succeeded is not in that set and does not publish again.
- The crates.io job skips a crate whose version is already on crates.io, so if it published `fiscalclock` and then failed on `fiscalclock-cli`, its re-run publishes only `fiscalclock-cli`.
- The NuGet job can be re-run at any time. It pushes with `--skip-duplicate`, which "treats any 409 Conflict response as a warning" ([`dotnet nuget push`](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-nuget-push)), so a version that is already there is left alone.
- **The first release of `fiscalclock-cli`.** Trusted publishing works only for a crate that already exists: "To get started with Trusted Publishing, you'll need to publish your first release manually" ([crates.io development update, July 2025](https://blog.rust-lang.org/2025/07/11/crates-io-development-update-2025-07/)). So in the first release that includes the CLI, the crates.io job publishes `fiscalclock` and then fails on `fiscalclock-cli`. The maintainer then checks out the tag and runs `cargo publish -p fiscalclock-cli --locked` with a short-lived personal API token (never stored in the repository or its secrets); the CLI's `fiscalclock = "=x.y.z"` dependency is the core the job has just published. Then add a trusted publisher for `fiscalclock-cli` on crates.io with the same repository, workflow (`release.yml`) and environment (`crates-io`) as `fiscalclock`, revoke the token, and re-run the failed job: it finds both versions on crates.io, publishes nothing, and lets `github-release` run.
- If the cause needs a code change, the version cannot be completed from this tag. Fix the cause on `main` and release the next patch version. Say in its changelog section which registries missed the earlier version.

## Reproducing a release

The release builds are reproducible: building the same commit again with the same tools gives the same bytes. The release workflow checks this for every published file, and anyone can repeat it.

- **What makes them reproducible.** The wheels take their date from the commit (`SOURCE_DATE_EPOCH`), which fixes the timestamp in the SBOM that maturin writes into each wheel; maturin already gives every file in a wheel the same fixed date. On Windows, the linker options `/Brepro` and `/DEBUG:NONE`, set in `build.yml`, replace the linker's timestamp with a content hash and leave out the reference to the debug-symbols file, whose identifier changes from build to build. The npm job dates its build the same way, which fixes the timestamp in the CycloneDX SBOM that `cargo-cyclonedx` writes into the tarball as `dist/fiscalclock.cdx.json`; `npm pack` gives every file a fixed date, and the crate and sdist need nothing extra. The .NET package takes the dates of its files from the commit too, and is compiled with `ContinuousIntegrationBuild`, which leaves the build folder's path out of the library.
- **To check a published file yourself**, check out the release tag and build it the way the matching job in [`.github/workflows/build.yml`](.github/workflows/build.yml) does: the Rust version that job installed (its log shows it), the same maturin (`.github/requirements/maturin.txt`) or wasm-bindgen (`Cargo.lock`) and Node.js versions, the same build container for Linux wheels, and, for wheels, `SOURCE_DATE_EPOCH` set to `git log -1 --format=%ct`. Then compare your file with the published one, for example with `cmp`.
- **What the check covers.** Both builds run on the same runner, in the same folder and with the same tools, so the check shows that the build has no timestamps, random values or leftovers from an earlier build. It does not show that a build in a different folder, or with a different Rust version, gives the same bytes.

## npm size budget

The `js` job in [`ci.yml`](.github/workflows/ci.yml) fails when the tarball that `npm pack` would publish, or the `.wasm` file in it, is larger than its budget. Each budget began as the size of the same file in 0.3.0 on npm plus 25%, rounded down to whole bytes. The tarball budget was raised for 0.5, which adds `describe`, `infer` and the MCP server: it is the 220,141 bytes that CI measured with them on 23 Dec 2026, after the `.wasm` file was optimised for size, plus 5%. The `.wasm` budget was raised for the `check` operation (ADR-0056): it is the 581,386 bytes that CI measured with `check` on 27 Dec 2026, plus 5%, rounded down.

| File | 0.3.0 on npm (bytes) | Budget (bytes) |
| --- | ---: | ---: |
| Packed tarball | 170,172 | 231,148 |
| `dist/wasm/fiscalclock_wasm_bg.wasm` | 461,900 | 610,455 |

Measured on 12 Dec 2026 from <https://registry.npmjs.org/fiscalclock/-/fiscalclock-0.3.0.tgz>, the tarball that `npm view fiscalclock@0.3.0 dist.tarball` names, whose SHA-1 equals that command's `dist.shasum` (`0a5dc74ee7c0130d1821b8f7e0fe92a117c81155`). The tarball size is its length in bytes, and the `.wasm` size is the one that `tar tvzf` lists for it.

The check measures a build without the CycloneDX SBOM that the release job adds as `dist/fiscalclock.cdx.json`; 0.3.0 has no SBOM either. To change a budget, change `TARBALL_BUDGET` or `WASM_BUDGET` in `ci.yml` and this table in the same pull request, and say why in it.

## After the release

- The website runs a published release, not the code on `main`. Move its `fiscalclock` pins to the new version in one pull request. `scripts/check_versions.py` lists the five files under "fiscalclock release the website runs".
