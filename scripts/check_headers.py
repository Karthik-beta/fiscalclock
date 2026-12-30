# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Checks that every tracked source file starts with a copyright line and an
SPDX licence identifier, as the OpenSSF Best Practices criteria
copyright_per_file and license_per_file ask.

Standard library only. Run with ``python -I scripts/check_headers.py``;
``--fix`` adds the header to files that lack it. Generated files get it from
their generator, so --fix leaves them alone.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# REUSE-IgnoreStart
COPYRIGHT = "SPDX-FileCopyrightText: The fiscalclock contributors"
LICENSE = "SPDX-License-Identifier: MIT OR Apache-2.0"
# REUSE-IgnoreEnd
SLASH = (".rs", ".ts", ".mjs", ".js", ".cs", ".go")
BLOCK = (".css", ".c", ".h")
HASH = (".py", ".pyi", ".sh")
DASH = (".lean",)
SUFFIXES = SLASH + HASH + BLOCK + DASH + (".astro",)
GENERATED = "Do not edit."


def header(path):
    if path.suffix in HASH:
        return [f"# {COPYRIGHT}", f"# {LICENSE}"]
    if path.suffix in BLOCK:
        return [f"/* {COPYRIGHT} */", f"/* {LICENSE} */"]
    if path.suffix in DASH:
        return [f"-- {COPYRIGHT}", f"-- {LICENSE}"]
    return [f"// {COPYRIGHT}", f"// {LICENSE}"]


def has_header(lines):
    top = "\n".join(lines[:6])
    return COPYRIGHT in top and LICENSE in top


def fixed(path, lines):
    # After a shebang, or inside an Astro component's frontmatter fence.
    at = 1 if lines and (lines[0].startswith("#!") or (path.suffix == ".astro" and lines[0] == "---")) else 0
    return lines[:at] + header(path) + lines[at:]


def main():
    fix = "--fix" in sys.argv[1:]
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    missing = []
    for name in names.decode().split("\0"):
        path = ROOT / name
        if path.suffix not in SUFFIXES or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        if has_header(lines):
            continue
        if fix and GENERATED not in "\n".join(lines[:3]):
            path.write_text("\n".join(fixed(path, lines)), encoding="utf-8", newline="")
        else:
            missing.append(name)
    for name in missing:
        print(f"{name}: no copyright and SPDX licence header in its first lines")
    return 1 if missing else 0


if __name__ == "__main__":
    # Self-check of the insertion rules.
    assert fixed(Path("a.py"), ["#!/usr/bin/env python3", "x"])[1] == f"# {COPYRIGHT}"
    assert fixed(Path("a.astro"), ["---", "import x"])[1] == f"// {COPYRIGHT}"
    assert fixed(Path("a.rs"), ["//! doc"])[2] == "//! doc"
    assert fixed(Path("a.lean"), ["import A"]) == [f"-- {COPYRIGHT}", f"-- {LICENSE}", "import A"]
    assert ".lean" in SUFFIXES
    sys.exit(main())
