#!/usr/bin/env python3
# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Fail if a benchmark got slower than on the base commit (Roadmap, Gate G).

    check_bench.py BASE_OUTPUT HEAD_OUTPUT
    check_bench.py --self-test

Each file holds the output of ROUNDS runs of fiscalclock-bench, taken on one
runner, base and head in turns. A case fails when the fastest head time is
more than THRESHOLD above the fastest base time. bench/README.md records the
measurements behind both numbers.
"""

import re
import sys
from pathlib import Path

ROUNDS = 3
THRESHOLD = 0.25

ROW = re.compile(r"\| (\S+) \| `(\w+)` \| ([^|]+) \| ([\d.]+) (ns|µs|ms) \|")
UNITS = {"ns": 1.0, "µs": 1e3, "ms": 1e6}
RECORDED = Path(__file__).resolve().parents[1] / "bench" / "same-runner.tsv"


def fastest(text):
    """The fastest time of each case, in nanoseconds, over every run in text."""
    best = {}
    for definition, op, given, value, unit in ROW.findall(text):
        case = f"{definition} {op} ({given.strip()})"
        time = float(value) * UNITS[unit]
        best[case] = min(time, best.get(case, time))
    return best


def slower(base, head):
    """The cases over the threshold, as (case, head / base - 1)."""
    return [(case, head[case] / base[case] - 1) for case in base
            if case in head and head[case] > base[case] * (1 + THRESHOLD)]


def self_test():
    """On the recorded runs of one unchanged build: it passes, a slowdown fails."""
    jobs = {}
    for line in RECORDED.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            job, run, case, ns = line.split("\t")
            jobs.setdefault(job, {}).setdefault(case, {})[int(run)] = float(ns)
    assert jobs, f"no data in {RECORDED}"
    for job, cases in jobs.items():
        base = {c: min(runs[2 * i + 1] for i in range(ROUNDS)) for c, runs in cases.items()}
        head = {c: min(runs[2 * i + 2] for i in range(ROUNDS)) for c, runs in cases.items()}
        assert not slower(base, head), f"job {job}: unchanged build fails: {slower(base, head)}"
        doubled = {c: 2 * t for c, t in head.items()}
        assert len(slower(base, doubled)) == len(cases), f"job {job}: a doubled time passes"
    row = "| d | `op` | in | {} |\n"
    assert slower(fastest(row.format("1.0 µs")), fastest(row.format("1.3 µs")))
    assert not slower(fastest(row.format("1.0 µs")), fastest(row.format("1.2 µs")))
    print(f"self-test passed on {len(jobs)} recorded jobs")


def main(args):
    if args == ["--self-test"]:
        self_test()
        return 0
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    base, head = (fastest(Path(p).read_text(encoding="utf-8")) for p in args)
    shared = [case for case in base if case in head]
    if not shared:
        print("no case is in both outputs", file=sys.stderr)
        return 1
    print("| Case | Base | Head | Change |\n| --- | ---: | ---: | ---: |")
    for case in shared:
        print(f"| {case} | {base[case]:.0f} ns | {head[case]:.0f} ns | {head[case] / base[case] - 1:+.0%} |")
    failed = slower(base, head)
    for case, change in failed:
        print(f"\nFAIL: {case} is {change:.0%} slower; the threshold is {THRESHOLD:.0%}.")
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))  # cspell:ignore argv
