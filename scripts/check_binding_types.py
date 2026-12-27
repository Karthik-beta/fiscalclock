# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Checks the bindings' closed and named types against the Rust core (ADR-0030, rule 4).

The error codes, levels and fixed dimension columns written in the TypeScript
layer, the Python wrapper, the .NET types and the Go package must equal, in order, those of the
Rust core, and the core's error codes must be those of the catalogue in
spec/api-v1.md. Prints one line per check and exits 1 if any differs. Run from anywhere: ``python -I scripts/check_binding_types.py``.
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def block(text: str, start: str, end: str) -> str:
    i = text.index(start) + len(start)
    return text[i : text.index(end, i)]


def snake(name: str) -> str:
    """A .NET member name in the core's spelling: ``DayOfYear`` is ``day_of_year``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def main() -> int:
    error_rs = read("crates/core/src/error.rs")
    calendar_rs = read("crates/core/src/calendar.rs")
    dimension_rs = read("crates/core/src/dimension.rs")
    spec = read("spec/api-v1.md")
    ts = read("bindings/js/ts/index.ts")
    py = read("bindings/python/python/fiscalclock/__init__.py")
    cs = read("bindings/dotnet/src/Types.cs")
    go_errors = read("bindings/go/errors.go")
    go_types = read("bindings/go/types.go")

    core_codes = re.findall(r'=> "([A-Z_]+)"', block(error_rs, "pub const fn as_str", "\n    }\n"))
    catalogue = (spec + "\n## ").split("## Error catalogue", 1)[1].split("\n## ", 1)[0]
    spec_codes = re.findall(r"^\| `([A-Z_]+)` \|", catalogue, re.MULTILINE)
    ts_codes = re.findall(r'"([A-Z_]+)"', block(ts, "export type ErrorCode =", ";"))
    py_codes = re.findall(r'"([A-Z_]+)"', block(py, "ErrorCode = Literal[", "]"))
    cs_codes = [snake(x).upper() for x in re.findall(r"^    (\w+),$", block(cs, "public enum ErrorCode\n{", "}"), re.MULTILINE)]
    go_codes = re.findall(r' ErrorCode = "([A-Z_]+)"', go_errors)

    core_levels = re.findall(r'=> "([a-z]+)"', block(calendar_rs, "pub const fn name", "\n    }\n"))
    ts_levels = re.findall(r'"([a-z]+)"', block(ts, "export type Level =", ";"))
    py_levels = re.findall(r'"([a-z]+)"', block(py, "Level = Literal[", "]"))
    cs_levels = [snake(x) for x in re.findall(r"^    (\w+),$", block(cs, "public enum Level\n{", "}"), re.MULTILINE)]
    go_levels = re.findall(r' Level = "([a-z]+)"', go_types)

    core_columns = re.findall(r'"([a-z_]+)"', block(dimension_rs, "pub const FIXED_COLUMNS", "];"))
    ts_columns = re.findall(r"^  ([a-z_]+): ", block(ts, "export interface DimensionRow {", "}"), re.MULTILINE)
    py_columns = re.findall(r"^    ([a-z_]+): ", block(py, "class _DimensionColumns(TypedDict):", "\n\n"), re.MULTILINE)
    cs_columns = [snake(x) for x in re.findall(r"^    public required \w+ (\w+) ", cs, re.MULTILINE)]
    go_columns = re.findall(r'json:"([a-z_]+)"', block(go_types, "type DimensionRow struct {", "}"))

    checks = [
        ("error codes: spec/api-v1.md catalogue, in any order", sorted(core_codes), sorted(spec_codes)),
        ("error codes: TypeScript ErrorCode", core_codes, ts_codes),
        ("error codes: Python ErrorCode", core_codes, py_codes),
        ("error codes: .NET ErrorCode", core_codes, cs_codes),
        ("error codes: Go ErrorCode", core_codes, go_codes),
        ("levels: TypeScript Level", core_levels, ts_levels),
        ("levels: Python Level", core_levels, py_levels),
        ("levels: .NET Level", core_levels, cs_levels),
        ("levels: Go Level", core_levels, go_levels),
        ("dimension columns: TypeScript DimensionRow", core_columns, ts_columns),
        ("dimension columns: Python DimensionRow", core_columns, py_columns),
        ("dimension columns: .NET DimensionRow", core_columns, cs_columns),
        ("dimension columns: Go DimensionRow", core_columns, go_columns),
    ]
    failed = False
    for name, expected, actual in checks:
        if expected and expected == actual:
            print(f"ok: {name} ({len(actual)})")
            continue
        failed = True
        print(f"FAIL: {name}")
        print(f"  missing: {[x for x in expected if x not in actual]}")
        print(f"  extra: {[x for x in actual if x not in expected]}")
        if set(expected) == set(actual):
            print("  same values in a different order")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
