# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Checks that no tracked Rust, C# or Go file uses `unsafe`, except
crates/ffi/src/lib.rs: a C interface is made of raw pointers.

The compiler refuses it too where a crate has ``#![forbid(unsafe_code)]``. This
also covers tests, examples, fuzz targets and crates added later. Code that a
macro or a dependency generates is not covered.

Standard library only. Run with ``python -I scripts/check_unsafe.py``.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {"crates/ffi/src/lib.rs"}
SUFFIXES = {".rs", ".cs", ".go", ".csproj", ".props", ".targets"}
UNSAFE = re.compile(r"\bunsafe\b|allow\(unsafe_code\)|<AllowUnsafeBlocks>\s*true", re.IGNORECASE)


def uses(text):
    """The numbers of the lines that use `unsafe` outside a line comment."""
    lines = enumerate(text.split("\n"), 1)
    return [number for number, line in lines if UNSAFE.search(re.sub(r"(^|\s)//.*", "", line))]


def main():
    assert uses("// unsafe\n#![forbid(unsafe_code)]\nlet url = 1; // unsafe") == []
    assert uses('unsafe { f() }\n#[unsafe(no_mangle)]\nimport "unsafe"\n#![allow(unsafe_code)]') == [1, 2, 3, 4]
    assert uses("<AllowUnsafeBlocks>true</AllowUnsafeBlocks>") == [1]
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    found = 0
    for name in names.decode().split("\0"):
        path = ROOT / name
        if path.suffix not in SUFFIXES or name in ALLOWED or not path.is_file():
            continue
        for number in uses(path.read_text(encoding="utf-8")):
            print(f"{name}:{number}: `unsafe` is allowed only in crates/ffi/src/lib.rs")
            found = 1
    return found


if __name__ == "__main__":
    sys.exit(main())
