# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Runs every check CI runs, from a fresh clone, and prints PASS or FAIL per command.

The commands are those in AGENTS.md "Build, test and lint", split into the groups
in GROUPS. Each command's output goes to target/check/logs/<name>.log, and the
last 20 lines of a failing log are printed. The python group builds the wheel in
its own virtual environment at target/check/venv, with the maturin version that
.github/workflows/ci.yml pins. Lint commands take their file lists from
git ls-files, so untracked copies are never linted. The transcripts group
compares the files the rust, mcp, python, js, c, dotnet and go groups write in the
same run, so name those groups too.

``--changed`` runs only what the files changed since origin/main can affect, by
the rules of changed_jobs.py, which CI uses too. It runs the light commands and
lists the heavy ones (builds, tests, proofs) as left to CI; ``--heavy``, or naming
a group, runs those as well. ``--json`` prints the results as a report instead.

Standard library only, and needs Python 3.11 or later. Run with
``python -I scripts/check.py [--changed] [--json] [--list] [group ...]``. With no
group and no ``--changed`` it runs everything. It exits 1 if any command failed. A
command whose tool is not installed counts as failed, except under ``--changed``
without a group: there it is listed as NOT RUN, and CI runs it.
"""

import argparse
import difflib
import filecmp
import functools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

if sys.version_info < (3, 11):
    sys.exit("check.py needs Python 3.11 or later")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # -I leaves the script's folder out
import changed_jobs

CHECK = ROOT / "target" / "check"
VENV = CHECK / "venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WHEELS = CHECK / "wheels"
TRANSCRIPTS = ROOT / "target" / "transcripts"
STARTED = time.time()

# cmd.exe, which runs npm's .cmd shims on Windows, refuses lines over 8191 characters.
ARGS_LIMIT = 6000
CHECK_JSONSCHEMA = "check-jsonschema==0.39.0"
YAMLLINT = "yamllint==1.38.0"
ZIZMOR = "zizmor==1.32.0"
REUSE = "reuse[charset-normalizer]==6.3.0"

HINTS = {
    "cargo": "install the Rust toolchain with rustup",
    "node": "install Node.js 24 or later",
    "npm": "install Node.js 24 or later",
    "uv": "install uv, for example with pip install uv",
    "uvx": "install uv, for example with pip install uv",
    "markdownlint-cli2": "npm install --global markdownlint-cli2",
    "cspell": "npm install --global cspell",
    "lychee": "cargo install lychee --locked",
    "dotnet": "install the .NET 10 SDK",
    "go": "install Go 1.26 or later",
    "lake": "Lean is not installed, so no proof was checked. Install elan (https://github.com/leanprover/elan), "
            "which fetches the version in formal/lean-toolchain, or leave the proofs to CI",
}


def pinned(path, pattern):
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.M)
    if not match:
        sys.exit(f"{path} no longer matches {pattern!r}; update scripts/check.py")
    return match.group(1)


WASM2GO = pinned(".github/workflows/go.yml", r'WASM2GO_VERSION: "([^"]+)"')
CBINDGEN = pinned(".github/workflows/ci.yml", r'CBINDGEN_VERSION: "([^"]+)"')
WASM_BINDGEN = pinned("Cargo.lock", r'name = "wasm-bindgen"\nversion = "([^"]+)"')
MSRV = pinned("crates/core/Cargo.toml", r'^rust-version = "([^"]+)"')
FUZZ_NIGHTLY = "+" + pinned(".github/workflows/ci.yml", r"FUZZ_NIGHTLY: (\S+)")
PANDAS = pinned("conformance/generators/pandas_vectors.py", r'^PANDAS_VERSION = "([^"]+)"')
DUCKDB = pinned("cli/tests/load_check.py", r'^DUCKDB_VERSION = "([^"]+)"')
PYARROW = pinned("cli/tests/load_check.py", r'^PYARROW_VERSION = "([^"]+)"')
JSONSCHEMA = pinned("scripts/check_definition_schema.py", r'^JSONSCHEMA_VERSION = "([^"]+)"')

# MSBuild reads environment variables as properties; Fiscalclock.csproj uses this one.
NATIVE_DIR = {"NativeDir": str(Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target")) / "release")}


class Files(tuple):
    """The tracked files matching these git pathspecs; always the last argument."""


class Step(NamedTuple):
    """One command: an argument list, or a function that takes the log file and returns success."""

    name: str
    run: object
    desc: str = ""
    cwd: str = ""
    env: dict | None = None
    clean: Path | None = None
    gate: bool = False


def cargo_tool_version(log, tool, crate, wanted):
    exe = shutil.which(tool)
    found = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.split()[-1:] if exe else []
    print(f"wanted {tool} {wanted}; installed: {found[0] if found else 'none'}", file=log)
    if found != [wanted]:
        print(f"run: cargo install {crate} --version {wanted} --locked", file=log)
        return False
    return True


def node_version(log):
    exe = shutil.which("node")
    found = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip() if exe else ""
    print(f"installed Node.js: {found or 'none'}", file=log)
    if not re.match(r"v(\d+)", found) or int(found[1:].split(".")[0]) < 24:
        print("the website needs Node.js 24 or later", file=log)
        return False
    return True


def verify_claims(log):
    script = "research/verification/verify_claims.py"
    ran = subprocess.run([sys.executable, "-X", "utf8", "-I", script], cwd=ROOT, capture_output=True)
    log.write(ran.stderr.decode("utf-8", "replace"))
    got = ran.stdout.decode("utf-8").splitlines()
    want = (ROOT / "research/verification/expected_output.txt").read_text(encoding="utf-8").splitlines()
    diff = list(difflib.unified_diff(want, got, "expected_output.txt", script, lineterm=""))
    print("\n".join(diff), file=log)
    return ran.returncode == 0 and not diff


def transcripts_match(log, language, prefix=""):
    paths = {name: TRANSCRIPTS / f"{prefix}{name}.txt" for name in ("rust", language)}
    for name, path in paths.items():
        if not path.exists() or path.stat().st_mtime < STARTED:
            print(f"{path.relative_to(ROOT).as_posix()} was not written by this run; "
                  f"run: python -I scripts/check.py rust mcp {language} transcripts", file=log)
            return False
    same = filecmp.cmp(paths["rust"], paths[language], shallow=False)
    print(f"{prefix}rust.txt and {prefix}{language}.txt {'match' if same else 'differ'}", file=log)
    return same


def lean_targets(files):
    """The Lake targets to build: the changed Lean modules and every module that imports one."""
    if files is None or {"formal/lakefile.toml", "formal/lean-toolchain"} & set(files):
        return ["FiscalModel"]
    imports = {}
    for path in (ROOT / "formal").glob("FiscalModel/**/*.lean"):
        module = ".".join(path.relative_to(ROOT / "formal").with_suffix("").parts)
        imports[module] = set(re.findall(r"^import (\S+)", path.read_text(encoding="utf-8"), re.M))
    found = {name[len("formal/"):-len(".lean")].replace("/", ".") for name in files
             if re.fullmatch(r"formal/FiscalModel(/.+)?\.lean", name)}
    # FiscalModel.lean imports the others, so it builds them all. A deleted module
    # does too, because any file, that one included, may still import it.
    if found - set(imports):
        return ["FiscalModel"]
    while more := {module for module, needs in imports.items() if needs & found} - found:
        found |= more
    return sorted(found)


def lean_proofs(log):
    targets = lean_targets(CHANGED)
    if not targets:
        print("no Lean module changed", file=log)
        return True
    return run_command(Step("", ["lake", "build", "--wfail", *targets], cwd="formal"), log)


def lean_axioms(log):
    if not run_command(Step("", ["lake", "build", "--wfail"], cwd="formal"), log):
        return False
    ran = subprocess.run([shutil.which("lake"), "env", "lean", "Axioms.lean"], cwd=ROOT / "formal", capture_output=True)
    got = ran.stdout.decode("utf-8").splitlines()
    want = (ROOT / "formal/axioms.expected.txt").read_text(encoding="utf-8").splitlines()
    print("\n".join(difflib.unified_diff(want, got, "axioms.expected.txt", "Axioms.lean", lineterm="")), file=log)
    log.write(ran.stderr.decode("utf-8", "replace"))
    return ran.returncode == 0 and got == want


CHANGED = None  # the changed files under --changed; None checks everything

GROUPS = {
    "rust": [
        Step("fmt", ["cargo", "fmt", "--all", "--check"]),
        Step("clippy", ["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"]),
        Step("test", ["cargo", "test", "--release", "-p", "fiscalclock", "--locked"]),
        Step("previous_vectors", [sys.executable, "-I", "scripts/previous_vectors.py"]),
        Step("json_api", ["cargo", "test", "-p", "fiscalclock", "--locked", "--test", "json_api"]),
        Step("definition_schema", ["cargo", "test", "-p", "fiscalclock-schema", "--locked"]),
        Step("doc", ["cargo", "doc", "--no-deps", "-p", "fiscalclock"], env={"RUSTDOCFLAGS": "-D warnings"}),
        Step("wasm_build", ["cargo", "build", "-p", "fiscalclock", "--target", "wasm32-unknown-unknown", "--release"]),
        Step("package", ["cargo", "package", "-p", "fiscalclock", "--locked"]),
        Step("msrv", ["cargo", f"+{MSRV}", "check", "-p", "fiscalclock", "-p", "fiscalclock-cli",
                      "-p", "fiscalclock-ffi", "-p", "fiscalclock-mcp", "--locked"]),
        Step("msrv_conformance", ["cargo", f"+{MSRV}", "test", "--release", "-p", "fiscalclock", "--locked",
                                  "--test", "conformance"]),
        Step("deny", ["cargo", "deny", "--locked", "check"]),
        Step("bench", ["cargo", "run", "--release", "--locked", "-p", "fiscalclock-bench"]),
        Step("bench_compare", [sys.executable, "-I", "scripts/check_bench.py", "--self-test"]),
        Step("behaviour", [sys.executable, "-I", "scripts/behaviour.py", "compare", "origin/main"]),
        Step("behaviour_self_test", [sys.executable, "-I", "scripts/behaviour.py", "--self-test"]),
    ],
    "cli": [
        Step("cli_test", ["cargo", "test", "--release", "-p", "fiscalclock-cli", "--locked"]),
        Step("cli_package", ["cargo", "package", "-p", "fiscalclock", "-p", "fiscalclock-cli", "--locked"]),
        Step("cli_load", ["uv", "run", "--no-project", "--with", f"duckdb=={DUCKDB}", "--with", f"pyarrow=={PYARROW}",
                          "python", "-I", "cli/tests/load_check.py",
                          Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target")) / "release" / "fiscalclock"]),
    ],
    "mcp": [
        Step("mcp_test", ["cargo", "test", "-p", "fiscalclock-mcp", "--locked"]),
        Step("mcp_schemas", ["uv", "run", "--no-project", "--with", f"jsonschema=={JSONSCHEMA}",
                             "python", "-I", "crates/mcp/tests/check_schemas.py"]),
    ],
    "python": [
        Step("py_venv", [sys.executable, "-m", "venv", VENV]),
        Step("py_maturin", [VENV_PYTHON, "-m", "pip", "install", "--require-hashes", "-r", ".github/requirements/maturin.txt"]),
        Step(
            "py_wheel",
            [VENV_PYTHON, "-m", "maturin", "build", "--release", "--locked", "--out", WHEELS,
             "--manifest-path", "bindings/python/Cargo.toml", "--interpreter", VENV_PYTHON],
            clean=WHEELS,
        ),
        Step(
            "py_install",
            [VENV_PYTHON, "-m", "pip", "install", "--force-reinstall", "--no-deps", "--no-index",
             "--find-links", WHEELS, "fiscalclock"],
        ),
        Step("py_hypothesis", [VENV_PYTHON, "-m", "pip", "install", "--require-hashes", "-r",
                               ".github/requirements/hypothesis.txt"]),
        Step("py_tests", [VENV_PYTHON, "-m", "unittest", "discover", "-s", "bindings/python/tests"]),
        Step("py_binding_types", [sys.executable, "-I", "scripts/check_binding_types.py"]),
        Step("py_mypy", [VENV_PYTHON, "-m", "pip", "install", "--require-hashes", "-r", ".github/requirements/mypy.txt"]),
        Step("py_typecheck", [VENV_PYTHON, "-m", "mypy", "--strict", "bindings/python/typecheck/usage.py"]),
        Step("py_typecheck_310", [VENV_PYTHON, "-m", "mypy", "--strict", "--python-version", "3.10",
                                  "bindings/python/typecheck/usage.py"]),
        Step("py_pandas", [VENV_PYTHON, "-m", "pip", "install", "--require-hashes", "-r", ".github/requirements/pandas.txt"]),
        Step("py_pandas_tests", [VENV_PYTHON, "-m", "unittest", "discover", "-s", "bindings/python/tests",
                                 "-p", "test_pandas.py"]),
        Step("py_typecheck_pandas", [VENV_PYTHON, "-m", "mypy", "--strict",
                                     "bindings/python/typecheck/usage_pandas.py"]),
        Step("py_arrow", [VENV_PYTHON, "-m", "pip", "install", "--require-hashes", "-r", ".github/requirements/arrow.txt"]),
        Step("py_arrow_tests", [VENV_PYTHON, "-m", "unittest", "discover", "-s", "bindings/python/tests/arrow"]),
        Step("py_typecheck_arrow", [VENV_PYTHON, "-m", "mypy", "--strict", "bindings/python/typecheck/usage_arrow.py"]),
        Step("py_arrow_bench", [VENV_PYTHON, "-I", "bench/arrow.py"]),
    ],
    "js": [
        Step("wasm_bindgen_version", functools.partial(cargo_tool_version, tool="wasm-bindgen", crate="wasm-bindgen-cli",
                                                       wanted=WASM_BINDGEN),
             "wasm-bindgen --version equals the version in Cargo.lock", gate=True),
        Step("js_install", ["npm", "ci"], cwd="bindings/js"),
        Step("js_build", ["npm", "run", "build"], cwd="bindings/js"),
        Step("js_tests", ["npm", "test"], cwd="bindings/js"),
        Step("js_typecheck", ["npm", "run", "typecheck"], cwd="bindings/js"),
    ],
    "c": [
        Step("c_test", ["cargo", "test", "--release", "-p", "fiscalclock-ffi", "--locked"]),
        Step("c_build", ["cargo", "build", "--release", "-p", "fiscalclock-ffi", "--locked"]),
        Step("c_suite", [sys.executable, "-I", "crates/ffi/tests/c_suite.py", "crates/ffi/include",
                         Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target")) / "release"]),
        Step("cbindgen_version", functools.partial(cargo_tool_version, tool="cbindgen", crate="cbindgen", wanted=CBINDGEN),
             "cbindgen --version equals the version in ci.yml", gate=True),
        Step("c_header", ["cbindgen", "--config", "crates/ffi/cbindgen.toml", "--verify",
                          "--output", "crates/ffi/include/fiscalclock.h", "crates/ffi/src/lib.rs"]),
    ],
    # bindings/dotnet/global.json picks the SDK, and dotnet looks for it from the working folder.
    "dotnet": [
        Step("dotnet_native", ["cargo", "build", "--release", "-p", "fiscalclock-ffi", "--locked"]),
        Step("dotnet_restore", ["dotnet", "restore", "tests", "--locked-mode"], cwd="bindings/dotnet"),
        Step("dotnet_tests", ["dotnet", "run", "--project", "tests", "--configuration", "Release", "--no-restore"],
             cwd="bindings/dotnet", env=NATIVE_DIR),
        Step("dotnet_pack", ["dotnet", "pack", "src", "--configuration", "Release", "--output", "packages"],
             cwd="bindings/dotnet", env=NATIVE_DIR, clean=ROOT / "bindings/dotnet/packages"),
        Step("dotnet_package_tests", ["dotnet", "run", "--project", "tests", "--configuration", "Release"],
             cwd="bindings/dotnet", env={"FromPackage": "true"}, clean=ROOT / "bindings/dotnet/tests/obj"),
    ],
    "go": [
        Step("go_module", ["cargo", "build", "--release", "-p", "fiscalclock-ffi", "--locked",
                           "--target", "wasm32-unknown-unknown"]),
        Step("go_core", ["go", "run", f"github.com/ncruces/wasm2go@v{WASM2GO}", "-pkg", "core",
                         "-o", "internal/core/core.go",
                         Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target"))
                         / "wasm32-unknown-unknown" / "release" / "fiscalclock.wasm"], cwd="bindings/go", gate=True),
        Step("go_vet", ["go", "vet", "."], cwd="bindings/go"),
        Step("go_test", ["go", "test", "."], cwd="bindings/go"),
    ],
    "transcripts": [
        Step("transcript_python", functools.partial(transcripts_match, language="python"),
             "target/transcripts/rust.txt equals target/transcripts/python.txt"),
        Step("transcript_js", functools.partial(transcripts_match, language="js"),
             "target/transcripts/rust.txt equals target/transcripts/js.txt"),
        Step("transcript_c", functools.partial(transcripts_match, language="c"),
             "target/transcripts/rust.txt equals target/transcripts/c.txt"),
        Step("transcript_dotnet", functools.partial(transcripts_match, language="dotnet"),
             "target/transcripts/rust.txt equals target/transcripts/dotnet.txt"),
        Step("transcript_go", functools.partial(transcripts_match, language="go"),
             "target/transcripts/rust.txt equals target/transcripts/go.txt"),
        Step("transcript_mcp_python", functools.partial(transcripts_match, language="python", prefix="mcp-"),
             "target/transcripts/mcp-rust.txt equals target/transcripts/mcp-python.txt"),
        Step("transcript_mcp_js", functools.partial(transcripts_match, language="js", prefix="mcp-"),
             "target/transcripts/mcp-rust.txt equals target/transcripts/mcp-js.txt"),
    ],
    "evidence": [
        Step("verify_claims", verify_claims, "verify_claims.py output equals expected_output.txt"),
        Step("generators", [sys.executable, "-I", "conformance/generators/check.py"]),
        Step("pandas_vectors", ["uv", "run", "--no-project", "--with", f"pandas=={PANDAS}",
                                "python", "-I", "conformance/generators/pandas_vectors.py", "--check"]),
        Step("vectors_schema", ["uv", "run", "--no-project", "--with", f"jsonschema=={JSONSCHEMA}",
                                "python", "-I", "scripts/check_definition_schema.py"]),
        Step("quotes", [sys.executable, "-I", "research/evidence/check_quotes.py", "--offline"]),
        Step("render_evidence", [sys.executable, "-I", "research/evidence/render_evidence.py", "--check"]),
        Step("versions", [sys.executable, "-I", "scripts/check_versions.py"]),
        Step("package_readmes", [sys.executable, "-I", "scripts/check_packages.py"]),
        Step("changelog", [sys.executable, "-I", "scripts/changelog.py", "check"]),
        Step("headers", [sys.executable, "-I", "scripts/check_headers.py"]),
        Step("unsafe", [sys.executable, "-I", "scripts/check_unsafe.py"]),
    ],
    "website": [
        Step("node_version", node_version, "node --version is 24 or later", gate=True),
        Step("site_install", ["npm", "ci", "--ignore-scripts"], cwd="website"),
        Step("site_build", ["npm", "run", "build"], cwd="website"),
        Step("site_check", ["npm", "run", "check"], cwd="website"),
        Step("site_tests", ["npm", "test"], cwd="website"),
        Step("site_examples", ["npm", "run", "test:examples"], cwd="website"),
        Step("site_links", ["lychee", "--config", "website/lychee.toml", "--no-progress",
                            "--root-dir", ROOT / "website" / "dist", "website/dist/**/*.html"]),
    ],
    # Needs the dated nightly and cargo-fuzz (fuzz/README.md); on Windows, also
    # the MSVC AddressSanitizer runtime on PATH.
    "fuzz": [
        Step("fuzz_fmt", ["cargo", FUZZ_NIGHTLY, "fmt", "--check"], cwd="fuzz"),
        Step("fuzz_clippy", ["cargo", FUZZ_NIGHTLY, "clippy", "--locked", "--all-targets", "--", "-D", "warnings"],
             cwd="fuzz"),
        Step("fuzz_seeds", [sys.executable, "-I", "fuzz/seed_corpus.py"]),
        *(
            Step(f"fuzz_{target}", ["cargo", FUZZ_NIGHTLY, "fuzz", "run", target, f"corpus/{target}", "--",
                                    "-max_total_time=60", "-timeout=10", "-rss_limit_mb=2048"], cwd="fuzz")
            for target in ("validate_json", "validate_structured", "parse_label", "parent_dimension", "cli_args", "describe", "infer", "mcp")
        ),
    ],
    # The same checks as lean.yml, with the small comparison that pull requests run.
    "lean": [
        Step("lean_controls_fit", [sys.executable, "-I", "scripts/lean_controls.py", "--check"]),
        Step("lean_toolchain", ["lake", "--version"], cwd="formal", gate=True),
        Step("lean_proofs", lean_proofs, "lake build --wfail, for the changed modules and those that import them", "formal"),
        Step("lean_axioms", lean_axioms, "the main theorems use only the axioms in axioms.expected.txt", "formal"),
        Step("lean_replay", ["lake", "env", "leanchecker", "--verbose", "FiscalModel"], cwd="formal"),
        Step("lean_compare_build", ["lake", "build", "--wfail", "compare"], cwd="formal"),
        Step("lean_compare", ["cargo", "test", "--release", "-p", "fiscalclock", "--locked", "--test", "lean_model",
                              "--", "--ignored", "--nocapture"],
             env={"LEAN_COMPARE_BIN": str(ROOT / "formal/.lake/build/bin" / ("compare.exe" if os.name == "nt" else "compare"))}),
    ],
    "docs": [
        Step("markdownlint", ["markdownlint-cli2", "--no-globs", Files(("*.md",))]),
        Step("cspell", ["cspell", "--no-progress", "--config", "cspell.json",
                        Files(("*.md", "*.mdx", "*.yml", "*.yaml", "*.toml"))]),
        Step("yamllint", ["uvx", YAMLLINT, "--strict", Files(("*.yml", "*.yaml"))]),
        Step("local_links", ["lychee", "--config", "lychee.toml", "--no-progress", "--offline", Files(("*.md",))]),
        Step("reuse", ["uvx", "--from", REUSE, "reuse", "lint"]),
    ],
    "links": [
        Step("scores_online", [sys.executable, "-I", "scripts/check_scores.py", "--online"]),
        Step("lychee_md", ["lychee", "--config", "lychee.toml", "--no-progress", Files(("*.md",))]),
        Step("lychee_mdx", ["lychee", "--config", "lychee.toml", "--no-progress",
                            "--base-url", "https://fiscalclock.karthik.nz/", Files(("*.mdx",))]),
    ],
    "workflows": [
        Step("schema_issue_forms", ["uvx", CHECK_JSONSCHEMA, "--builtin-schema", "vendor.github-issue-forms",
                                    Files((".github/ISSUE_TEMPLATE/*.yml", ":(exclude).github/ISSUE_TEMPLATE/config.yml"))]),
        Step("schema_issue_config", ["uvx", CHECK_JSONSCHEMA, "--builtin-schema", "vendor.github-issue-config",
                                     ".github/ISSUE_TEMPLATE/config.yml"]),
        Step("schema_workflows", ["uvx", CHECK_JSONSCHEMA, "--builtin-schema", "vendor.github-workflows",
                                  Files((".github/workflows/*.yml",))]),
        Step("schema_discussions", ["uvx", CHECK_JSONSCHEMA, "--builtin-schema", "vendor.github-discussion",
                                    Files((".github/DISCUSSION_TEMPLATE/*.yml",))]),
        Step("schema_dependabot", ["uvx", CHECK_JSONSCHEMA, "--builtin-schema", "vendor.dependabot",
                                   ".github/dependabot.yml"]),
        Step("zizmor", ["uvx", ZIZMOR, "--offline", ".github/workflows"]),
        Step("scores", [sys.executable, "-I", "scripts/check_scores.py"]),
        Step("check_self_test", [sys.executable, "-I", "scripts/check.py", "--self-test"]),
        Step("pr_self_test", [sys.executable, "-I", "scripts/pr.py", "--self-test"]),
        Step("same_files_self_test", [sys.executable, "-I", "scripts/same_files.py", "--self-test"]),
        Step("flaky_self_test", [sys.executable, "-I", "scripts/flaky.py", "--self-test"]),
        Step("pr_bot_self_test", [sys.executable, "-I", "scripts/pr_bot.py", "--self-test"]),
    ],
}

# The CI job that runs a step is its group's name, except for these. The docs and
# consistency jobs run on every change.
ALWAYS = {"docs", "consistency"}
GROUP_JOBS = {"evidence": "verification", "workflows": "docs", "links": "weekly"}
STEP_JOBS = {
    "msrv": "msrv", "msrv_conformance": "msrv", "deny": "deny", "bench": "bench", "bench_compare": "bench",
    "behaviour": "behaviour", "behaviour_self_test": "behaviour",
    "py_binding_types": "consistency", "versions": "consistency", "package_readmes": "consistency",
    "changelog": "consistency", "headers": "consistency", "unsafe": "consistency",
}
# Steps that build nothing and take seconds. --changed runs only these.
LIGHT_GROUPS = {"evidence", "docs", "links", "workflows"}
LIGHT = {"fmt", "bench_compare", "behaviour_self_test", "py_binding_types", "lean_controls_fit"}
HEAVY = {"generators"}  # minutes of Python
# These check the whole Lean model, so --changed always leaves them to CI.
WHOLE_MODEL = {"lean_axioms", "lean_replay", "lean_compare_build", "lean_compare"}

# The report's code of a step is the prefix and the step's place in the list, for
# example RUST-002 for clippy. Codes are stable: add at the end, and never reorder.
CODES = {
    "RUST": "fmt clippy test previous_vectors json_api definition_schema doc wasm_build package msrv msrv_conformance "
            "deny bench bench_compare behaviour behaviour_self_test",
    "CLI": "cli_test cli_package cli_load",
    "MCP": "mcp_test mcp_schemas",
    "PY": "py_venv py_maturin py_wheel py_install py_hypothesis py_tests py_binding_types py_mypy py_typecheck "
          "py_typecheck_310 py_pandas py_pandas_tests py_typecheck_pandas py_arrow py_arrow_tests py_typecheck_arrow "
          "py_arrow_bench",
    "JS": "wasm_bindgen_version js_install js_build js_tests js_typecheck",
    "C": "c_test c_build c_suite cbindgen_version c_header",
    "NET": "dotnet_native dotnet_restore dotnet_tests dotnet_pack dotnet_package_tests",
    "GO": "go_module go_core go_vet go_test",
    "SAME": "transcript_python transcript_js transcript_c transcript_dotnet transcript_mcp_python transcript_mcp_js "
            "transcript_go",
    "EVID": "verify_claims generators pandas_vectors vectors_schema quotes render_evidence versions package_readmes "
            "changelog headers unsafe",
    "SITE": "node_version site_install site_build site_check site_tests site_examples site_links",
    "FUZZ": "fuzz_fmt fuzz_clippy fuzz_seeds fuzz_validate_json fuzz_validate_structured fuzz_parse_label "
            "fuzz_parent_dimension fuzz_cli_args fuzz_describe fuzz_infer fuzz_mcp",
    "LEAN": "lean_proofs lean_axioms lean_controls_fit lean_toolchain lean_replay lean_compare_build lean_compare",
    "DOCS": "markdownlint cspell yamllint local_links reuse changed_links",
    "LINK": "scores_online lychee_md lychee_mdx",
    "FLOW": "schema_issue_forms schema_issue_config schema_workflows schema_discussions schema_dependabot zizmor scores "
            "check_self_test pr_self_test same_files_self_test "
            "flaky_self_test pr_bot_self_test",
}
CODE_OF = {name: f"{prefix}-{number:03}" for prefix, names in CODES.items() for number, name in enumerate(names.split(), 1)}
RULE_PREFIXES = {"EVID", "DOCS", "LINK", "FLOW"}
RULES = {"fmt", "clippy", "go_vet", "doc", "package", "deny", "behaviour", "cli_package", "py_binding_types", "py_typecheck", "py_typecheck_310",
         "py_typecheck_pandas", "py_typecheck_arrow", "js_typecheck", "c_header", "site_check", "site_links", "fuzz_fmt", "fuzz_clippy"}
FIXES = {
    "fmt": "Run cargo fmt --all.",
    "fuzz_fmt": f"Run cargo {FUZZ_NIGHTLY} fmt in fuzz/.",
    "behaviour": "Restore the old answers, or, if the change is right by a published source, link the issue that explains it and add "
                 "a changelog fragment.",
    "cspell": "Correct the word, or add it to the file for its area in words/, in alphabetical order.",
    "changed_links": "Correct the link, or try again if the site is down.",
    "generators": "Run python -I conformance/generators/generate.py. Never edit a vector by hand.",
    "render_evidence": "Run python -I research/evidence/render_evidence.py.",
    "c_header": "Run cbindgen --config crates/ffi/cbindgen.toml --output crates/ffi/include/fiscalclock.h "
                "crates/ffi/src/lib.rs.",
}
# In these groups a step uses what the steps before it built or installed.
IN_ORDER = {"python", "js", "c", "dotnet", "go", "website"}
DOCS = {"FUZZ": "fuzz/README.md", "LEAN": "formal/README.md", "EVID": "AGENTS.md#evidence-rules",
        "FLOW": "AGENTS.md#security-scores"}


def job_of(group, step):
    # transcript_mcp_js compares the js job's transcript.
    language = step.name.rsplit("_", 1)[1] if group == "transcripts" else group
    return STEP_JOBS.get(step.name, GROUP_JOBS.get(group, language))


def is_light(group, step):
    return step.name in LIGHT or group in LIGHT_GROUPS and step.name not in HEAVY


def plan(files, groups, heavy):
    """The steps that a change to these files needs, the heavy ones among them that
    are left to CI, and the CI jobs that have no local command. None is every file."""
    jobs = set(changed_jobs.ALL.split()) if files is None else changed_jobs.jobs_for(files)
    jobs |= changed_jobs.workflows_for(files if files is not None else tracked(()))
    jobs |= ALWAYS
    run, left = {}, {}
    for group, steps in GROUPS.items():
        for step in steps:
            if job_of(group, step) in jobs and (not groups or group in groups):
                here = heavy or groups or is_light(group, step)
                chosen = run if here and step.name not in WHOLE_MODEL else left
                chosen.setdefault(group, []).append(step)
    pages = [f":(literal){name}" for name in files or () if name.endswith((".md", ".mdx"))]
    if pages and (not groups or "links" in groups):
        run["links"] = [Step("changed_links", ["lychee", "--config", "lychee.toml", "--no-progress", "--base-url",
                                               "https://fiscalclock.karthik.nz/", Files(pages)])]
    local = {job_of(group, step) for group, steps in GROUPS.items() for step in steps}
    return run, left, sorted(jobs - local - {"identical-output"})


def show(argument):
    if isinstance(argument, Files):
        return f"<tracked {' '.join(argument)}>"
    if argument == sys.executable:
        return "python"
    if isinstance(argument, Path) and argument.is_relative_to(ROOT):
        return argument.relative_to(ROOT).as_posix()
    return str(argument)


def tracked(patterns):
    listed = subprocess.run(["git", "ls-files", "-z", "--", *patterns], cwd=ROOT, capture_output=True, check=True)
    names = listed.stdout.decode("utf-8").split("\0")
    return [name for name in names if name and (ROOT / name).exists()]


def command_lines(argv):
    *head, last = argv
    if not isinstance(last, Files):
        return [[str(argument) for argument in argv]]
    head = [str(argument) for argument in head]
    lines, chunk, size = [], [], 0
    for name in tracked(last):
        if chunk and size + len(name) + 1 > ARGS_LIMIT:
            lines.append(head + chunk)
            chunk, size = [], 0
        chunk.append(name)
        size += len(name) + 1
    return lines + [head + chunk] if chunk else lines


def run_command(step, log):
    if step.clean:
        shutil.rmtree(step.clean, ignore_errors=True)
    env = {**os.environ, **(step.env or {})}
    for argv in command_lines(step.run):
        print("$", shlex.join(argv), file=log, flush=True)
        exe = shutil.which(argv[0])
        if exe is None:
            print(f"{argv[0]} not found: {HINTS.get(argv[0], 'install it and put it on PATH')}", file=log)
            return False
        ran = subprocess.run([exe, *argv[1:]], cwd=ROOT / step.cwd, env=env,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        if ran.returncode:
            return False
    return True


def command_text(step):
    where = f"cd {step.cwd} && " if step.cwd else ""
    where += "".join(f"{key}='{value}' " for key, value in (step.env or {}).items())
    return where + (step.desc if callable(step.run) else " ".join(show(argument) for argument in step.run))


ERROR_LINE = re.compile(r"\b(error|ERROR|FAIL|FAILED|panicked|declaration uses|Traceback|differs?)\b|^\s*(not ok \d|✖|MISSED|# (BAD|DEPRECATED|INVALID|MISSING|UNUSED) |\* \[\w+\] <)")
# A test list's own line comes before the details; passed tests, a library's frames and Python's carets say little.
TEST_LIST = re.compile(r"\.\.\. (ERROR|FAIL|FAILED)$")
NOISE = re.compile(r"""^  File ".*(?:site-packages|dist-packages|[Ll]ib[/\\]python).*\n(?:    .*\n)*|^[ ~^]*[~^][ ~^]*\n|^\s*(?:✔|ok \d+ |# Subtest).*\n|^.*\.\.\. ok\n"""
                   r"|^ *(?:Downloaded|Downloading|Compiling|Checking) .*\n", re.M)


def relevant(lines, limit=30):
    """The lines from just before the first error, or else the last ones, without the commands."""
    lines = [line[:300] for line in NOISE.sub("", "\n".join([*lines, ""])).splitlines() if not line.startswith("$ ")]
    first = next((n for n, line in enumerate(lines) if ERROR_LINE.search(line) and not TEST_LIST.search(line)), None)
    start = len(lines) - limit if first is None else first - 2
    return lines[max(0, start):][:limit]


def location(lines, cwd="", exists=lambda name: (ROOT / name).is_file()):
    """The first file:line in a log that names a file in the repository."""
    for line in lines:
        line = re.sub(r'File "([^"]+)", line (\d+)', r"\1:\2", line)  # Python's form
        for name, number in re.findall(r"((?:[A-Za-z]:)?[\w./\\-]+\.\w+):(\d+)", line):
            name = name.replace("\\", "/")
            for base in (ROOT / cwd, ROOT):
                path = Path(os.path.normpath(base / name))
                if path.is_relative_to(ROOT) and exists(path.relative_to(ROOT).as_posix()):
                    return f"{path.relative_to(ROOT).as_posix()}:{number}"
    return None


def missing_tool(lines):
    """The log line that says a tool is not installed, or None."""
    return next((line for line in lines if re.match(r"[\w.-]+ not found: ", line)), None)


def lean_detail(where, lines, read):
    """The theorem around a Lean error, and the goal that Lean left unsolved."""
    file, number = where.rsplit(":", 1)
    words = r"(?:@\[[^\]]*\]\s*|private\s+|protected\s+|noncomputable\s+)*(?:theorem|lemma|def|abbrev|instance|example)\b\s*([^\s:({\[]*)"
    above = reversed((read(file) or "").splitlines()[:int(number)])
    theorem = next((match[1] for line in above if (match := re.match(words, line))), None)
    start = next((n for n, line in enumerate(lines) if f"{file.rsplit('/', 1)[1]}:{number}:" in line), 0)
    end = next((n for n, line in enumerate(lines[start + 1:], start + 1)
                if re.match(r"(error|warning|info|trace): |\S+ \[\d+/\d+\]|Some required", line)), len(lines))
    message = lines[start:end]
    goal = next((n for n, line in enumerate(message) if line.startswith("⊢")), None)
    if goal is not None:
        rest = message[goal + 1:]
        message = [message[goal], *rest[:next((n for n, line in enumerate(rest) if not line.startswith(" ")), len(rest))]]
    elif "could not prove the goal" in message[0]:
        message = message[1:]  # omega prints a counterexample in place of the goal
    else:
        message = []
    return {"theorem": theorem or None, "goal": "\n".join(line[:300] for line in message[:30]) or None}


def differing_file(lines):
    """The file that same_files.py or cmp names."""
    for pattern in (r"first file that differs: (.+) \(", r"[\w./*-]+ ([\w./*-]+) differ: (?:char|byte) "):
        if match := next(filter(None, (re.match(pattern, line) for line in lines)), None):
            return match[1]
    return None


def failure(group, step, lines, **repository):
    """One failed step in the report format. repository has location's exists and
    lean_detail's read, for a commit that is not checked out."""
    code = CODE_OF[step.name]
    prefix = code.split("-")[0]
    missing = missing_tool(lines)
    if missing or step.gate:
        kind = "infrastructure"
    elif prefix == "LEAN":
        kind = "proof"
    else:
        kind = "rule" if prefix in RULE_PREFIXES or step.name in RULES else "test"
    exact = not callable(step.run) and not isinstance(step.run[-1], Files) and group not in IN_ORDER
    changed_flag = "--changed " if CHANGED is not None else ""
    read = repository.pop("read", lambda name: (ROOT / name).read_text(encoding="utf-8"))
    where = location(lines, step.cwd, **repository)
    extra = lean_detail(where, lines, read) if where and ".lean:" in where else {}
    if differs := differing_file(lines):
        extra["differs"] = differs
    reproduce = command_text(step) if exact else f"python -I scripts/check.py {changed_flag}{group}"
    if step.name == "lean_proofs" and where:
        reproduce = f"cd formal && lake build --wfail {where.split('.lean:')[0].removeprefix('formal/').replace('/', '.')}"
    return {
        "code": code,
        "job": job_of(group, step),
        "step": step.name,
        "kind": kind,
        "where": where,
        **extra,
        "log": relevant(lines),
        "reproduce": reproduce,
        "fix": missing.split(": ", 1)[1] if missing else FIXES.get(step.name),
        "docs": DOCS.get(prefix, "AGENTS.md#build-test-and-lint"),
    }


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")


def report(base, failures, head="HEAD"):
    """The report format's top level. overlaps needs GitHub, so it is null here."""
    behind = git("rev-list", "--count", f"{head}..{base}")
    merge = git("merge-tree", "--write-tree", "--name-only", "--no-messages", head, base)
    return {
        "schema": 1,
        "head": git("rev-parse", head).stdout.strip(),
        "behind_main": int(behind.stdout) if behind.returncode == 0 else None,
        "conflicts": merge.stdout.splitlines()[1:] if merge.returncode in (0, 1) and merge.stdout else None,
        "failures": failures,
        "overlaps": None,
    }


def self_test():
    names = [step.name for steps in GROUPS.values() for step in steps]
    assert len(names) == len(set(names)), "two steps share a name"
    assert set(CODE_OF) == {*names, "changed_links"}, set(CODE_OF) ^ {*names, "changed_links"}
    assert LIGHT | HEAVY | RULES | set(FIXES) | set(STEP_JOBS) <= set(CODE_OF)

    def steps(chosen):
        return {step.name for group in chosen.values() for step in group}

    run, left, ci = plan(["README.md"], [], False)
    assert {"cspell", "changelog", "zizmor", "changed_links"} <= steps(run) and "fmt" not in steps(run)
    assert not left and not ci, (left, ci)
    run, left, ci = plan(["crates/core/src/date.rs"], [], False)
    assert "fmt" in steps(run) and "changed_links" not in steps(run) and not {"clippy", "lean_proofs"} & steps(run)
    assert {"clippy", "msrv", "transcript_mcp_js", "lean_proofs"} <= steps(left) and not {"deny", "site_build"} & steps(left)
    assert {"semver", "coverage", "kani", "mutants"} <= set(ci), ci
    run, left, _ = plan(["bindings/python/src/lib.rs"], [], True)
    assert {"py_tests", "transcript_python", "test"} <= steps(run) and "transcript_js" not in steps(run) and not left
    run, left, _ = plan(["formal/FiscalModel/Weeks.lean", "deny.toml"], ["lean"], False)
    assert set(run) == {"lean"} and "lean_proofs" in steps(run) and steps(left) == WHOLE_MODEL
    run, left, ci = plan(None, [], False)
    assert set(names) - {step.name for step in GROUPS["links"]} == steps(run) | steps(left)
    assert "dbt" in ci

    assert lean_targets(["README.md", "formal/README.md"]) == []
    assert lean_targets(["formal/FiscalModel/PeriodExamples.lean"]) == ["FiscalModel.PeriodExamples"]
    weeks = lean_targets(["formal/FiscalModel/Weeks.lean"])
    assert {"FiscalModel.Weeks", "FiscalModel.Main", "FiscalModel.PeriodMain"} <= set(weeks)
    assert "FiscalModel.Dates" not in weeks and "FiscalModel" not in weeks
    for gone in ("formal/FiscalModel/Deleted.lean", "formal/FiscalModel.lean"):
        assert lean_targets([gone, "formal/FiscalModel/Weeks.lean"]) == lean_targets([gone]) == ["FiscalModel"]
    assert lean_targets(None) == lean_targets(["formal/lean-toolchain"]) == ["FiscalModel"]

    fmt, toolchain = GROUPS["rust"][0], GROUPS["lean"][1]
    bad = failure("rust", fmt, ["$ cargo", "Diff in scripts/check.py:12:", "error: x", *["y"] * 50])
    assert (bad["code"], bad["kind"], bad["where"]) == ("RUST-001", "rule", "scripts/check.py:12"), bad
    assert len(bad["log"]) == 30 and "$ cargo" not in bad["log"] and bad["reproduce"] == "cargo fmt --all --check"
    lean = failure("lean", GROUPS["lean"][2], ["x"] * 40 + ["warning: FiscalModel/Weeks.lean:66:8: declaration uses `sorry`", "error: build failed"])
    assert (lean["code"], lean["kind"], lean["where"]) == ("LEAN-001", "proof", "formal/FiscalModel/Weeks.lean:66"), lean
    assert "sorry" in lean["log"][2], lean
    assert lean["reproduce"] == "cd formal && lake build --wfail FiscalModel.Weeks", lean
    trace = ["test_a ... ERROR", "ERROR: test_a", "Traceback (most recent call last):", '  File "scripts/check.py", line 7, in x',
             "    call()", "    ~~~~^^", '  File "/usr/lib/python3.14/site-packages/y.py", line 9, in y', "    raise", "ValueError: no"]
    assert relevant(trace) == trace[:5] + trace[8:] and location(trace) == "scripts/check.py:7", relevant(trace)
    assert missing_tool(["$ lychee x", "lychee not found: install it"]) and not missing_tool(["error: file not found: x"])
    missing = failure("lean", toolchain, [f"lake not found: {HINTS['lake']}"])
    assert missing["kind"] == "infrastructure" and "no proof was checked" in missing["fix"], missing
    print("self-test passed")


def main():
    global CHANGED
    # A failing log can hold characters the console code page cannot encode,
    # and -I ignores PYTHONIOENCODING.
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("groups", nargs="*", metavar="group", help="one or more of: " + ", ".join(GROUPS))
    parser.add_argument("--changed", action="store_true", help="only what the files changed since --base can affect")
    parser.add_argument("--heavy", action="store_true", help="with --changed, also run the builds, tests and proofs")
    parser.add_argument("--base", default="origin/main", help="what --changed compares with (default: origin/main)")
    parser.add_argument("--json", action="store_true", help="print the results as a JSON report; progress goes to stderr")
    parser.add_argument("--list", action="store_true", help="print each group and its commands without running them")
    parser.add_argument("--self-test", action="store_true", help="test this script")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return 0
    unknown = [name for name in args.groups if name not in GROUPS]
    if unknown:
        parser.error(f"unknown group {', '.join(unknown)}; valid groups: {', '.join(GROUPS)}")
    if args.heavy and not args.changed:
        parser.error("--heavy goes with --changed; without --changed everything runs")
    progress = functools.partial(print, file=sys.stderr if args.json else sys.stdout, flush=True)
    left, ci_only = {}, []
    if args.changed:
        CHANGED = changed_jobs.changed(git("merge-base", args.base, "HEAD").stdout.strip())
        if CHANGED is None:
            progress(f"git cannot compare with {args.base}, so every file counts as changed")
        untracked = git("ls-files", "--others", "--exclude-standard").stdout.split("\n")[:-1]
        if untracked:
            progress(f"not checked, because git does not track them: {', '.join(untracked)}")
        chosen, left, ci_only = plan(CHANGED, args.groups, args.heavy)
    else:
        chosen = {group: GROUPS[group] for group in GROUPS if not args.groups or group in args.groups}
    left_lines = [f"LEFT TO CI {group}: {' '.join(step.name for step in steps)}" for group, steps in left.items()]
    if ci_only:
        left_lines.append(f"LEFT TO CI, with no local command: {' '.join(ci_only)}")

    if args.list:
        for group, steps in chosen.items():
            print(group)
            for step in steps:
                print(f"  {step.name}: {command_text(step)}")
        print("\n".join(left_lines), end="\n" if left_lines else "")
        return 0

    logs = CHECK / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    results, passed, failures, skipped, not_run = [], [], [], [], {}
    for group, steps in chosen.items():
        blocked = None
        for step in steps:
            path = (logs / f"{step.name}.log").relative_to(ROOT).as_posix()
            if blocked:
                results.append(f"FAIL {step.name} (skipped, see {blocked})")
                skipped.append(step.name)
                continue
            progress(f"running {step.name}")
            with open(ROOT / path, "w", encoding="utf-8") as log:
                try:
                    ok = step.run(log) if callable(step.run) else run_command(step, log)
                except OSError as error:
                    print(error, file=log)
                    ok = False
            if ok:
                results.append(f"PASS {step.name}")
                passed.append(step.name)
                continue
            lines = (ROOT / path).read_text(encoding="utf-8", errors="replace").splitlines()
            if args.changed and not args.groups and missing_tool(lines):
                not_run[step.name] = missing_tool(lines)
                continue
            results.append(f"FAIL {step.name} ({path})")
            failures.append(failure(group, step, lines))
            progress(f"--- {step.name} failed; last 20 lines of {path}")
            progress("\n".join(lines[-20:]))
            if step.gate:
                blocked = path
    if args.json:
        ci = [step.name for steps in left.values() for step in steps] + ci_only
        print(json.dumps({**report(args.base, failures), "passed": passed, "skipped": skipped,
                          "not_run": not_run, "left_to_ci": ci}, indent=2))
        return int(bool(failures))
    print("\n".join(results + [f"NOT RUN {name}: {why}" for name, why in not_run.items()] + left_lines))
    if left:
        how = " ".join(left) if args.heavy or args.groups else "--changed --heavy"
        print(f"What is left to CI was not checked here. To run it: python -I scripts/check.py {how}")
    if not_run:
        print(f"{len(passed)} passed, {len(failures)} failed, {len(not_run)} not run because a tool is missing. CI runs those.")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
