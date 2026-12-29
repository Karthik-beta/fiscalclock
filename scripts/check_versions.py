# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Checks that every package and manifest states the same version, and that
each pinned tool version agrees everywhere it is written.

With a tag argument (for example ``v0.1.0``), also checks that the tag names
that version. The pinned tools are the minimum supported Rust version, maturin,
wasm-bindgen, wasm2go, Go, cbindgen, pandas, duckdb, pyarrow, the CI lint tools and the release the website runs;
PINS lists every file that states one.

Standard library only, and needs Python 3.11 or later (``tomllib``). Run with
``python -I scripts/check_versions.py``.
"""

import json
import re
import sys
import tempfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    sys.exit("check_versions.py needs Python 3.11 or later (tomllib)")

ROOT = Path(__file__).resolve().parents[1]

CARGO_MSRV = r'^rust-version = "([^"]+)"'
RUST_AND_LATER = r"Rust (\d+\.\d+) and later"
MATURIN_ENV = r'MATURIN_VERSION: "([^"]+)"'
PANDAS_PIN = r"pandas==(\d+\.\d+\.\d+)"

# Each pin maps to (file, pattern) pairs. The pattern's one group is the
# version, and it must match at least once in the file.
PINS = {
    "minimum supported Rust version": [
        ("crates/core/Cargo.toml", CARGO_MSRV),
        ("bindings/python/Cargo.toml", CARGO_MSRV),
        ("bindings/js/Cargo.toml", CARGO_MSRV),
        ("cli/Cargo.toml", CARGO_MSRV),
        ("crates/ffi/Cargo.toml", CARGO_MSRV),
        ("crates/ffi/README.md", r"Rust (\d+\.\d+) or later"),
        ("crates/mcp/Cargo.toml", CARGO_MSRV),
        (".github/workflows/ci.yml", r'MSRV: "(\d+\.\d+)"'),
        ("AGENTS.md", r"cargo \+(\d+\.\d+) (?:check|test)"),
        ("README.md", RUST_AND_LATER),
        ("crates/core/README.md", r"Minimum supported Rust version: (\d+\.\d+)\."),
        ("website/src/content/docs/start-here/install.mdx", RUST_AND_LATER),
        ("website/src/content/docs/index.mdx", RUST_AND_LATER),
    ],
    "maturin": [
        (".github/requirements/maturin.txt", r"^maturin==(\S+) "),
        (".github/workflows/build.yml", MATURIN_ENV),
        ("AGENTS.md", r"needs maturin (\d+\.\d+\.\d+)"),
    ],
    "mypy": [
        (".github/requirements/mypy.txt", r"^mypy==(\S+) "),
        ("AGENTS.md", r"mypy==(\d+\.\d+\.\d+)"),
    ],
    "wasm-bindgen": [
        ("bindings/js/Cargo.toml", r'^wasm-bindgen = "=([^"]+)"'),
        ("Cargo.lock", r'name = "wasm-bindgen"\nversion = "([^"]+)"'),
    ],
    "wasm2go": [
        (".github/workflows/go.yml", r'WASM2GO_VERSION: "([^"]+)"'),
        ("AGENTS.md", r"wasm2go@v(\d+\.\d+\.\d+)"),
        ("bindings/go/README.md", r"wasm2go@v(\d+\.\d+\.\d+)"),
        ("bindings/go/package.sh", r'^WASM2GO_VERSION="([^"]+)"'),
    ],
    # The release packages the Go package with the Go that go.yml tests it with.
    "Go": [
        (".github/workflows/go.yml", r'go-version: "([^"]+)"'),
        (".github/workflows/build.yml", r'go-version: "([^"]+)"'),
    ],
    "cbindgen": [
        (".github/workflows/ci.yml", r'CBINDGEN_VERSION: "([^"]+)"'),
        ("AGENTS.md", r"cbindgen --version (\d+\.\d+\.\d+)"),
    ],
    "pandas": [
        ("conformance/generators/pandas_vectors.py", r'(?:^PANDAS_VERSION = "|pandas==)(\d+\.\d+\.\d+)'),
        ("conformance/generators/README.md", PANDAS_PIN),
        (".github/workflows/docs.yml", PANDAS_PIN),
    ],
    "duckdb": [
        ("cli/tests/load_check.py", r'(?:^DUCKDB_VERSION = "|duckdb==)(\d+\.\d+\.\d+)'),
        (".github/workflows/ci.yml", r"duckdb==(\d+\.\d+\.\d+)"),
    ],
    "pyarrow": [
        ("cli/tests/load_check.py", r'(?:^PYARROW_VERSION = "|pyarrow==)(\d+\.\d+\.\d+)'),
        (".github/workflows/ci.yml", r"pyarrow==(\d+\.\d+\.\d+)"),
    ],
    "jsonschema": [
        ("scripts/check_definition_schema.py", r'(?:^JSONSCHEMA_VERSION = "|jsonschema==)(\d+\.\d+\.\d+)'),
        ("crates/mcp/tests/check_schemas.py", r"jsonschema==(\d+\.\d+\.\d+)"),
        (".github/workflows/ci.yml", r"jsonschema==(\d+\.\d+\.\d+)"),
        ("AGENTS.md", r"with jsonschema==(\d+\.\d+\.\d+)"),
    ],
    "yamllint": [
        (".github/workflows/docs.yml", r"yamllint==(\d+\.\d+\.\d+)"),
        ("scripts/check.py", r"yamllint==(\d+\.\d+\.\d+)"),
    ],
    "check-jsonschema": [
        (".github/workflows/docs.yml", r"check-jsonschema==(\d+\.\d+\.\d+)"),
        ("AGENTS.md", r"check-jsonschema==(\d+\.\d+\.\d+)"),
        ("scripts/check.py", r"check-jsonschema==(\d+\.\d+\.\d+)"),
    ],
    "reuse": [
        (".github/workflows/docs.yml", r"reuse\[charset-normalizer\]==(\d+\.\d+\.\d+)"),
        ("scripts/check.py", r"reuse\[charset-normalizer\]==(\d+\.\d+\.\d+)"),
    ],
    "zizmor": [
        (".github/workflows/docs.yml", r"zizmor==(\d+\.\d+\.\d+)"),
        ("AGENTS.md", r"zizmor==(\d+\.\d+\.\d+)"),
        ("scripts/check.py", r"zizmor==(\d+\.\d+\.\d+)"),
    ],
    # The site runs the published packages, so these may lag the version above,
    # but every language's examples must run the same release.
    "fiscalclock release the website runs": [
        ("website/package.json", r'^    "fiscalclock": "([^"]+)"'),
        ("website/package-lock.json", r'"node_modules/fiscalclock": \{\n\s+"version": "([^"]+)"'),
        ("website/examples/python/requirements.txt", r"^fiscalclock==(\S+)$"),
        ("website/examples/rust/Cargo.toml", r'^fiscalclock = "=([^"]+)"'),
        ("website/examples/rust/Cargo.lock", r'name = "fiscalclock"\nversion = "([^"]+)"'),
    ],
}


def toml(path):
    return tomllib.loads((ROOT / path).read_text(encoding="utf-8"))


def pin_versions(pin, places, root=ROOT):
    found = {}
    for path, pattern in places:
        text = (root / path).read_text(encoding="utf-8")
        versions = re.findall(pattern, text, re.M)
        if not versions:
            sys.exit(f"{pin}: {path} no longer matches {pattern!r}; update PINS in scripts/check_versions.py")
        for number, version in enumerate(versions, 1):
            found[f"{path} ({number})" if len(versions) > 1 else path] = from_pep440(version)
    return found


def from_pep440(version):
    """A Python package's version in the SemVer spelling of the other manifests.

    A release candidate is ``0.4.0rc1`` in Python (PEP 440) and ``0.4.0-rc.1``
    in Cargo and npm (SemVer); a release is spelled the same in both.
    """
    return re.sub(r"rc(\d+)$", r"-rc.\1", version)


def self_test():
    """A release that packages with another wasm2go or Go than the tests use is reported."""
    for pin, path in (("wasm2go", "bindings/go/package.sh"), ("Go", ".github/workflows/build.yml")):
        with tempfile.TemporaryDirectory() as folder:
            for name, pattern in PINS[pin]:
                text = (ROOT / name).read_text(encoding="utf-8")
                if name == path:
                    text = re.sub(pattern, lambda m: m[0].replace(m[1], "0.0.0"), text, flags=re.M)
                copy = Path(folder, name)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_text(text, encoding="utf-8")
            found = pin_versions(pin, PINS[pin], Path(folder))
            assert found[path] == "0.0.0" and len(set(found.values())) == 2, found


def main():
    self_test()
    found = {
        "crates/core/Cargo.toml": toml("crates/core/Cargo.toml")["package"]["version"],
        "bindings/python/Cargo.toml": toml("bindings/python/Cargo.toml")["package"]["version"],
        "bindings/python/pyproject.toml": from_pep440(toml("bindings/python/pyproject.toml")["project"]["version"]),
        "bindings/js/Cargo.toml": toml("bindings/js/Cargo.toml")["package"]["version"],
        "cli/Cargo.toml": toml("cli/Cargo.toml")["package"]["version"],
        "crates/ffi/Cargo.toml": toml("crates/ffi/Cargo.toml")["package"]["version"],
        "crates/mcp/Cargo.toml": toml("crates/mcp/Cargo.toml")["package"]["version"],
        "bindings/js/package.json": json.loads((ROOT / "bindings/js/package.json").read_text(encoding="utf-8"))["version"],
        "bindings/js/package-lock.json": json.loads((ROOT / "bindings/js/package-lock.json").read_text(encoding="utf-8"))["version"],
        "bindings/dotnet/src/Fiscalclock.csproj": re.search(
            r"<Version>([^<]+)</Version>", (ROOT / "bindings/dotnet/src/Fiscalclock.csproj").read_text(encoding="utf-8"))[1],
        "CITATION.cff": re.search(r'^version: "([^"]+)"', (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.M)[1],
    }
    # Its own workspace, so no other check sees this lock file.
    lock = toml("integrations/duckdb/Cargo.lock")["package"]
    found["integrations/duckdb/Cargo.lock (fiscalclock)"] = next(
        p["version"] for p in lock if p["name"] == "fiscalclock")
    init = (ROOT / "bindings/python/python/fiscalclock/__init__.py").read_text(encoding="utf-8")
    declared = re.search(r'^__version__ = "([^"]+)"', init, re.M)
    if not declared:
        sys.exit('bindings/python/python/fiscalclock/__init__.py has no line of the form __version__ = "x.y.z"')
    found["bindings/python/python/fiscalclock/__init__.py"] = from_pep440(declared.group(1))
    for path in ("bindings/python/Cargo.toml", "bindings/js/Cargo.toml", "cli/Cargo.toml",
                 "crates/ffi/Cargo.toml", "crates/mcp/Cargo.toml"):
        pin = toml(path)["dependencies"]["fiscalclock"]["version"]
        found[f"{path} (fiscalclock dependency)"] = pin.removeprefix("=")
    for path in ("bindings/python/Cargo.toml", "bindings/js/Cargo.toml"):
        pin = toml(path)["dependencies"]["fiscalclock-mcp"]["version"]
        found[f"{path} (fiscalclock-mcp dependency)"] = pin.removeprefix("=")
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    found["server.json"] = server["version"]
    found["server.json (npm package)"] = server["packages"][0]["version"]
    if len(sys.argv) > 1:
        found["tag"] = sys.argv[1].removeprefix("v")
    for where, version in found.items():
        print(f"{version}  {where}")
    problems = ["versions differ"] if len(set(found.values())) != 1 else []
    for pin, places in PINS.items():
        pinned = pin_versions(pin, places)
        print(f"{pin}:")
        for where, version in pinned.items():
            print(f"{version}  {where}")
        if len(set(pinned.values())) != 1:
            problems.append(f"{pin} differs: " + ", ".join(f"{version} in {where}" for where, version in pinned.items()))
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
