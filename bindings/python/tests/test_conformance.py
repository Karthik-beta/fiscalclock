# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Replays the shared conformance stream through the Python package.

It also writes the raw output of every case to ``target/transcripts/python.txt``.
The Rust and JavaScript runners write the same transcript, and CI requires the
three files to be identical byte for byte.
"""

import json
import unittest
from pathlib import Path

import fiscalclock

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "conformance" / "cases.jsonl"
TRANSCRIPT = ROOT / "target" / "transcripts" / "python.txt"


def same(a, b):
    """JSON equality that keeps true and 1 apart, unlike Python's ==."""
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def subset(want, got):
    if isinstance(want, dict) and isinstance(got, dict):
        return all(k in got and subset(v, got[k]) for k, v in want.items())
    return same(want, got)


def error_matches(want, got):
    return (
        same(want["code"], got["code"])
        and same(want["path"], got["path"])
        and ("details" not in want or same(want["details"], got["details"]))
    )


def run_case(case):
    if case["op"] == "validate":
        return fiscalclock.validate_json(case["definition"])
    if case["op"] == "infer":
        return fiscalclock.infer_json(case["args"])
    return fiscalclock.call_json(case["definition"], case["op"], case["args"])


def check_case(out, case):
    got = json.loads(out)
    if "expect" in case:
        return same(case["expect"], got)
    if "expect_subset" in case:
        return subset(case["expect_subset"], got)
    errors = got.get("errors", []) if isinstance(got, dict) else []
    want = case["expect_error"]
    if isinstance(want, list):
        return len(want) == len(errors) and all(error_matches(w, g) for w, g in zip(want, errors))
    return bool(errors) and error_matches(want, errors[0])


class Conformance(unittest.TestCase):
    def test_every_case_passes(self):
        lines, failures = [], []
        with CASES.open(encoding="utf-8") as stream:
            for line in stream:
                case = json.loads(line)
                out = run_case(case)
                lines.append(f"{case['id']}\t{out}\n")
                if not check_case(out, case):
                    failures.append(f"{case['id']}: {case['op']} {case['args']} -> {out[:600]}")
        self.assertTrue(lines, f"no cases in {CASES}")
        TRANSCRIPT.parent.mkdir(parents=True, exist_ok=True)
        with open(TRANSCRIPT, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(lines)
        self.assertEqual(failures, [], f"{len(failures)} of {len(lines)} cases failed")


if __name__ == "__main__":
    unittest.main()
