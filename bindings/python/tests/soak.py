# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Memory soak of the Python package: ADR-0040 Gate G.

Every operation is called ``--calls`` times (default 1,000,000), successful and
failing calls in turn, each operation in a fresh process. Memory is sampled
after ``--warmup`` calls (default 10,000) and after the last one, and must not
grow by more than ``TOLERANCE``. Run against an installed wheel, with pyarrow and
Polars (``.github/requirements/arrow.txt``)::

    python bindings/python/tests/soak.py [--calls N] [--group NAME]

What each measure can and cannot catch:

- ``refcounts``: ``sys.getrefcount`` of the objects passed to and used by the
  calls. Catches a reference the extension or wrapper takes and never drops on
  those objects only. ``sys.gettotalrefcount`` needs a debug build of CPython.
- ``blocks``: ``sys.getallocatedblocks()``, the live blocks of CPython's
  allocator. Catches leaked Python objects of any kind, not Rust memory.
- ``tracemalloc``: bytes allocated through Python's allocators, not Rust memory.
- ``rss``: the process's resident memory (Linux only). The only measure that
  sees Rust allocations, but coarse: a leak smaller than the tolerance, or one
  that fits in memory the allocator already holds, does not show.
"""

from __future__ import annotations

import argparse
import datetime
import functools
import gc
import inspect
import json
import os
import re
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

import fiscalclock as fc

ROOT = Path(__file__).resolve().parents[3]

# The most each measure may grow between the two samples. A real leak grows
# with the call count (990,000 calls separate the samples), so these small
# fixed allowances cannot hide one of even one object per thousand calls. In
# Rust memory they can hide up to 4 bytes per call, or 419 with --calls 20000.
TOLERANCE = {
    "refcounts": 10,  # interpreter caches may take a few references once
    "blocks": 500,  # free lists and specialisation caches hold a bounded number
    "tracemalloc": 64 * 1024,  # the same caches, and the samples themselves
    "rss": 4 * 1024 * 1024,  # allocator arenas and fragmentation
}


def growth(before: dict[str, int], after: dict[str, int]) -> list[str]:
    """The measures that grew by more than their tolerance."""
    return [name for name in before if after[name] - before[name] > TOLERANCE[name]]


def sample(watched: list[object]) -> dict[str, int]:
    gc.collect()
    out = {
        "refcounts": sum(sys.getrefcount(o) for o in watched),
        "blocks": sys.getallocatedblocks(),
        "tracemalloc": tracemalloc.get_traced_memory()[0],
    }
    statm = Path("/proc/self/statm")
    if statm.exists():
        out["rss"] = int(statm.read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    return out


def run(thunks: list, first: int, end: int) -> None:
    count = len(thunks)
    for i in range(first, end):
        try:
            thunks[i % count]()
        except fc.FiscalclockError:
            pass


def soak(thunks: list, watched: list[object], calls: int, warmup: int) -> tuple[list[str], str]:
    tracemalloc.start()
    run(thunks, 0, warmup)
    before = sample(watched)
    run(thunks, warmup, calls)
    after = sample(watched)
    tracemalloc.stop()
    report = ", ".join(f"{k} {after[k] - before[k]:+d}" for k in before)
    return growth(before, after), report


def failed(thunk) -> bool:
    try:
        out = thunk()
    except fc.FiscalclockError:
        return True
    if isinstance(out, str):
        return out.startswith('{"errors"')
    return isinstance(out, dict) and "errors" in out


@functools.cache
def date_columns() -> list:
    """A week of dates as a pyarrow and a Polars column. Imported on the first call,
    so that neither library is in the processes that soak the other operations."""
    import polars
    import pyarrow

    days = [datetime.date(2024, 1, 29) + datetime.timedelta(n) for n in range(7)]
    return [pyarrow.array(days), polars.Series(days)]


def build_cases() -> tuple[dict[str, tuple[list, list]], list[object]]:
    """For each public operation, its successful and its failing calls; and the
    objects whose reference counts are watched."""
    retail = (ROOT / "docs/examples/retail-4-5-4.json").read_text(encoding="utf-8")
    # A fixed-date year validates fastest, which matters where validation is the call.
    simple = (ROOT / "docs/examples/april-march.json").read_text(encoding="utf-8")
    mapping = json.loads(simple)
    cal = fc.FiscalCalendar(retail)
    quarter = cal.period("quarter", 2023, 4)
    year = cal.period("year", 2023)
    stamp = datetime.datetime(2024, 2, 3)
    day, start, end = "2024-02-03", "2024-01-29", "2024-02-05"
    good_args = '{"date":"2024-02-03"}'
    ends = ["2024-03-31", "2025-03-31"]
    ends_text = json.dumps({"year_ends": ends})
    # A match, a mismatch and an unknown label.
    rows = [
        {"label": "FY2023 Q4", "start": "2023-10-29", "end": "2024-02-03"},
        {"label": "FY2023 Q4", "start": "2023-10-29", "end": "2024-01-27"},
        {"label": "nonsense", "start": "2023-10-29", "end": "2024-02-03"},
    ]
    c = fc.FiscalCalendar
    cases = {
        "validate": ([lambda: fc.validate(mapping)], [lambda: fc.validate("{}"), lambda: fc.validate("not json")]),
        "validate_json": ([lambda: fc.validate_json(simple)], [lambda: fc.validate_json("{}")]),
        "call_json": (
            [lambda: fc.call_json(simple, "locate", good_args)],
            [lambda: fc.call_json("{}", "locate", good_args), lambda: fc.call_json(simple, "nope", "{}")],
        ),
        "infer": ([lambda: fc.infer(ends)], [lambda: fc.infer([]), lambda: fc.infer(["bad"])]),
        "infer_json": ([lambda: fc.infer_json(ends_text)], [lambda: fc.infer_json("{}")]),
        "FiscalCalendar": (
            [lambda: c(simple), lambda: c(mapping)],
            [lambda: c("{}"), lambda: c("not json")],
        ),
        "FiscalCalendar.calendar_id": ([lambda: cal.calendar_id], []),
        "FiscalCalendar.canonical_json": ([lambda: cal.canonical_json], []),
        "FiscalCalendar.call_json": (
            [lambda: cal.call_json("locate", good_args), lambda: cal.call_json("validate", "{}")],
            [lambda: cal.call_json("nope", "{}"), lambda: cal.call_json("locate", "not json")],
        ),
        "FiscalCalendar.locate": ([lambda: cal.locate(day)], [lambda: cal.locate("2024-02-30"), lambda: cal.locate(stamp)]),
        "FiscalCalendar.locate_arrow": (
            [lambda: cal.locate_arrow(date_columns()[0]), lambda: cal.locate_arrow(date_columns()[1])],
            [lambda: cal.locate_arrow(date_columns()[0].cast("int32")), lambda: cal.locate_arrow([day])],
        ),
        "FiscalCalendar.period": ([lambda: cal.period("quarter", 2023, 4)], [lambda: cal.period("quarter", 2023, 9)]),
        "FiscalCalendar.shift": ([lambda: cal.shift(quarter, 1)], [lambda: cal.shift(quarter, 10**9)]),
        "FiscalCalendar.parent": ([lambda: cal.parent(quarter)], [lambda: cal.parent(year)]),
        "FiscalCalendar.children": ([lambda: cal.children(quarter, "period")], [lambda: cal.children(quarter, "year")]),
        "FiscalCalendar.years": ([lambda: cal.years(2023, 2024)], [lambda: cal.years(2025, 2024)]),
        "FiscalCalendar.format": ([lambda: cal.format(quarter)], [lambda: cal.format(quarter, "nope")]),
        "FiscalCalendar.parse": ([lambda: cal.parse("FY2023 Q4")], [lambda: cal.parse("nonsense")]),
        # One week of rows keeps a million calls feasible.
        "FiscalCalendar.dimension": ([lambda: cal.dimension(start, end)], [lambda: cal.dimension(end, start)]),
        "FiscalCalendar.dimension_csv": ([lambda: cal.dimension_csv(start, end)], [lambda: cal.dimension_csv(end, start)]),
        "FiscalCalendar.overlapping": (
            [lambda: cal.overlapping("period", start, end)],
            [lambda: cal.overlapping("period", end, start)],
        ),
        "FiscalCalendar.to_date": ([lambda: cal.to_date("quarter", day)], [lambda: cal.to_date("quarter", "bad")]),
        "FiscalCalendar.trailing": ([lambda: cal.trailing("period", day, 3)], [lambda: cal.trailing("period", day, 0)]),
        "FiscalCalendar.check": (
            [lambda: cal.check(rows, "inclusive")],
            [lambda: cal.check(rows, "nope"), lambda: cal.check([{"label": "FY2023"}], "inclusive")],
        ),
        "FiscalCalendar.explain": ([lambda: cal.explain(day)], [lambda: cal.explain("bad")]),
        # describe takes no arguments, so the typed method cannot fail.
        "FiscalCalendar.describe": ([lambda: cal.describe()], [lambda: cal.call_json("describe", "not json")]),
    }
    watched = [
        retail, simple, mapping, day, start, end, good_args, ends, ends_text, rows, stamp,
        cal, quarter, year, type(cal._cal), fc.FiscalCalendar, fc.FiscalclockError, fc.Period,
    ]
    return cases, watched


# The groups that run as separate CI jobs: the operations that validate a
# definition or try several are much slower. Everything else is "core".
GROUPS = {
    "validate": {"validate", "validate_json", "call_json", "FiscalCalendar"},
    "infer": {"infer", "infer_json"},
}


def group_of(name: str) -> str:
    return next((g for g, names in GROUPS.items() if name in names), "core")


def check_complete(cases: dict) -> None:
    """Fails if the package or the spec has an operation with no case."""
    functions = {n for n in fc.__all__ if inspect.isfunction(getattr(fc, n))}
    members = {f"FiscalCalendar.{n}" for n in vars(fc.FiscalCalendar) if not n.startswith("_")}
    public = functions | members | {"FiscalCalendar"}
    assert set(cases) == public, f"no soak case, or no such member: {sorted(set(cases) ^ public)}"
    # TypedDicts subclass dict; a new class with methods needs cases here.
    classes = {n for n in fc.__all__ if isinstance(v := getattr(fc, n), type) and not issubclass(v, dict)}
    known = {"FiscalCalendar", "FiscalclockError", "Period", "Location", "ToDate", "LocateColumns"}
    assert classes == known, f"classes changed: {sorted(classes ^ known)}"
    spec = (ROOT / "spec/api-v1.md").read_text(encoding="utf-8")
    table = spec.split("\n## Operations\n", 1)[1].split("\n\nArgument keys", 1)[0]
    operations = set(re.findall(r"^\| `(\w+)` \|", table, re.MULTILINE))
    missing = operations - {n.removeprefix("FiscalCalendar.") for n in cases}
    assert operations and not missing, f"spec operations with no soak case: {sorted(missing)}"


def self_test() -> None:
    """The growth check must fail on deliberate leaks."""
    held = "held " + str(os.getpid())
    kept: list = []
    grew, _ = soak([lambda: kept.append(bytearray(1024))], [held], 20_000, 1_000)
    expected = {"blocks", "tracemalloc"} | ({"rss"} if Path("/proc/self/statm").exists() else set())
    assert expected <= set(grew), f"self-test: a memory leak was not seen: {grew}"
    kept.clear()
    grew, _ = soak([lambda: kept.append(held)], [held], 20_000, 1_000)
    assert "refcounts" in grew, f"self-test: a reference leak was not seen: {grew}"
    print("self-test: the deliberate leaks were caught")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=int, default=1_000_000, help="calls of each operation")
    parser.add_argument("--warmup", type=int, default=10_000, help="calls before the first sample")
    parser.add_argument("--group", choices=["core", *GROUPS], help="soak one group only")
    parser.add_argument("--only", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.calls < 2 or args.warmup < 0:
        parser.error("--calls must be at least 2, and --warmup at least 0")
    warmup = min(args.warmup, args.calls // 2)
    cases, watched = build_cases()

    if args.only:
        good, bad = cases[args.only]
        for thunk in good:
            assert not failed(thunk), f"{args.only}: a call meant to succeed failed"
        for thunk in bad:
            assert failed(thunk), f"{args.only}: a call meant to fail succeeded"
        began = time.monotonic()
        grew, report = soak(good + bad, watched, args.calls, warmup)
        verdict = f"FAIL ({', '.join(grew)} grew)" if grew else "ok"
        print(f"{args.only}: {verdict}; {args.calls} calls in {time.monotonic() - began:.1f} s; {report}")
        return 1 if grew else 0

    check_complete(cases)
    self_test()
    if not Path("/proc/self/statm").exists():
        print("note: rss is not measured on this system")
    status = 0
    for name in cases:
        if args.group in (None, group_of(name)):
            # A fresh process, so memory one operation freed cannot hide the next one's leak.
            command = [sys.executable, __file__, "--only", name, "--calls", str(args.calls), "--warmup", str(warmup)]
            sys.stdout.flush()
            status |= subprocess.run(command).returncode != 0
    return status


if __name__ == "__main__":
    sys.exit(main())
