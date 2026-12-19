# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Flatten the committed vectors into the shared conformance stream (ADR-0041)."""

import argparse
import json
from pathlib import Path

CONFORMANCE = Path(__file__).resolve().parents[1]
VECTORS = CONFORMANCE / "vectors"
STREAM = CONFORMANCE / "cases.jsonl"
STALE = "cases.jsonl is missing or stale. Run python -I conformance/generators/cases.py"


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def stream_bytes():
    paths = sorted(VECTORS.rglob("*.json"), key=lambda path: path.relative_to(VECTORS).as_posix())
    lines = []
    for path in paths:
        name = path.relative_to(VECTORS).as_posix()
        vector = json.loads(path.read_text(encoding="utf-8"))
        definition = compact(vector["definition"])
        for index, case in enumerate(vector["cases"]):
            record = {"id": f"{name}#{index}", "definition": definition, **case}
            record["args"] = compact(case["args"])
            lines.append(compact(record) + "\n")
    if not lines:
        raise ValueError(f"no conformance cases under {VECTORS}")
    return "".join(lines).encode("utf-8")


def is_current():
    return STREAM.is_file() and STREAM.read_bytes() == stream_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare with the committed stream")
    args = parser.parse_args()
    if args.check:
        if not is_current():
            parser.exit(1, STALE + "\n")
    else:
        STREAM.write_bytes(stream_bytes())


if __name__ == "__main__":
    main()
