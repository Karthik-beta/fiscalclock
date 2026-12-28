# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""``FiscalCalendar.locate_arrow`` against the per-value API (ADR-0057).

Needs pyarrow and Polars (``.github/requirements/arrow.txt``), so it is in its
own folder, which the discovery of ``bindings/python/tests`` does not enter.
"""

import ctypes
import datetime as dt
import gc
import itertools
import json
import os
import unittest
from pathlib import Path

import polars as pl
import pyarrow as pa

import fiscalclock

ROOT = Path(__file__).resolve().parents[4]
CASES = ROOT / "conformance" / "cases.jsonl"
CAL = fiscalclock.FiscalCalendar((ROOT / "docs" / "examples" / "retail-4-5-4.json").read_text(encoding="utf-8"))
LEVELS = ("year", "quarter", "period", "week")
DATES = [dt.date(2023, 1, 29), None, dt.date(2024, 2, 3), dt.date(1950, 6, 1), None, dt.date(2026, 12, 27)]


def expected_row(location):
    """The row for one Location, given as the core's JSON."""
    row = {"date": location["date"], "fiscal_year": location["year"]["year"]}
    row.update((level, location[level]["index"]) for level in LEVELS[1:])
    row.update((f"day_of_{level}", location[f"day_of_{level}"]) for level in LEVELS)
    for level in LEVELS:
        row.update((f"{level}_{bound}", location[level][bound]) for bound in ("start", "end_exclusive", "last_day"))
    for level in LEVELS:
        name = "week_is_extra_week" if level == "week" else f"{level}_has_extra_week"
        row[name] = location[level]["has_extra_week"]
    row.update((f"days_in_{level}", location[level]["days"]) for level in LEVELS)
    row.update((f"{level}_weeks", location[level]["weeks"]) for level in LEVELS)
    return {k: dt.date.fromisoformat(v) if isinstance(v, str) else v for k, v in row.items()}


COLUMNS = list(expected_row(json.loads(CAL.call_json("locate", '{"date":"2024-02-03"}'))))


def expected(cal, dates):
    return [
        dict.fromkeys(COLUMNS)
        if date is None
        else expected_row(json.loads(cal.call_json("locate", json.dumps({"date": date.isoformat()}))))
        for date in dates
    ]


def rows(located):
    """The rows, after Arrow's own full check of the exported buffers."""
    table = pa.table(located)
    table.validate(full=True)
    return table.to_pylist()


def date32(dates):
    return pa.array(dates, pa.date32())


class Exports:
    """An object whose only Arrow method is ``name``, which calls ``export``."""

    def __new__(cls, name, export):
        return type("Exports", (), {name: lambda self, requested_schema=None: export()})()


def conformance_dates():
    """For the definition of every ``locate`` conformance case: the calendar, the
    dates it locates, and each date it refuses with the error."""
    by_definition = {}
    with CASES.open(encoding="utf-8") as stream:
        for case in map(json.loads, stream):
            if case["op"] == "locate":
                by_definition.setdefault(case["definition"], []).append(json.loads(case["args"]).get("date"))
    for definition, texts in by_definition.items():
        if "errors" in fiscalclock.validate(definition):
            continue
        cal = fiscalclock.FiscalCalendar(definition)
        good, bad = [], []
        for text in texts:
            try:
                date = dt.date.fromisoformat(text)
            except (TypeError, ValueError):
                continue  # Not a date, so no Arrow column can hold it.
            try:
                cal.locate(date)
            except fiscalclock.FiscalclockError as error:
                bad.append((date, error.errors[0]))
            else:
                good.append(date)
        yield cal, good, bad


class SameAsPerValue(unittest.TestCase):
    def test_every_conformance_case(self):
        located = failed = 0
        for cal, good, bad in conformance_dates():
            self.assertEqual(rows(cal.locate_arrow(date32(good))), expected(cal, good))
            for date, error in bad:
                with self.assertRaises(fiscalclock.FiscalclockError) as raised:
                    cal.locate_arrow(date32([None, date]))
                self.assertEqual(raised.exception.errors, [{**error, "path": "dates[1]"}])
            located += len(good)
            failed += len(bad)
        self.assertGreater(located, 3000)
        self.assertGreater(failed, 0)

    def test_column_order_and_types(self):
        schema = pa.table(CAL.locate_arrow(date32(DATES))).schema
        self.assertEqual(schema.names, COLUMNS)
        for name, value in expected(CAL, [dt.date(2024, 2, 3)])[0].items():
            want = {dt.date: pa.date32(), bool: pa.bool_(), int: pa.int32()}[type(value)]
            self.assertEqual(schema.field(name).type, want, name)
            self.assertTrue(schema.field(name).nullable, name)

    def test_nulls(self):
        self.assertEqual(rows(CAL.locate_arrow(date32(DATES))), expected(CAL, DATES))
        self.assertEqual(pa.table(CAL.locate_arrow(date32(DATES)))["week"].null_count, 2)
        self.assertEqual(rows(CAL.locate_arrow(date32([None] * 9))), expected(CAL, [None] * 9))

    def test_a_calendar_without_whole_weeks_has_null_week_counts(self):
        text = (ROOT / "docs" / "examples" / "april-march.json").read_text(encoding="utf-8")
        cal = fiscalclock.FiscalCalendar(text)
        got = rows(cal.locate_arrow(date32(DATES)))
        self.assertEqual(got, expected(cal, DATES))
        self.assertIsNone(got[0]["year_weeks"])

    def test_empty(self):
        for column in (date32([]), pa.chunked_array([], pa.date32()), pl.Series([], dtype=pl.Date)):
            table = pa.table(CAL.locate_arrow(column))
            self.assertEqual((table.num_rows, table.schema.names), (0, COLUMNS))

    def test_chunks(self):
        chunks = pa.chunked_array([date32(DATES[:1]), date32([]), date32(DATES[1:4]), date32(DATES[4:])])
        table = pa.table(CAL.locate_arrow(chunks))
        self.assertEqual(table.to_pylist(), expected(CAL, DATES))
        self.assertEqual([len(c) for c in table["date"].chunks], [1, 0, 3, 2])

    def test_slices(self):
        dates = [None if i % 3 == 0 else dt.date(2020, 1, 1) + dt.timedelta(days=9 * i) for i in range(40)]
        for start, length in itertools.product((0, 1, 7, 8, 9, 17), (0, 1, 8, 20)):
            piece = date32(dates).slice(start, length)
            self.assertEqual(piece.offset, start)
            self.assertEqual(rows(CAL.locate_arrow(piece)), expected(CAL, dates[start : start + length]))

    def test_polars(self):
        series = pl.Series("sold_on", DATES, dtype=pl.Date)
        frame = pl.DataFrame(CAL.locate_arrow(series))
        self.assertEqual(frame.rows(named=True), expected(CAL, DATES))
        sliced = CAL.locate_arrow(series.append(series)[4:9])
        self.assertEqual(pl.DataFrame(sliced).rows(named=True), expected(CAL, (DATES * 2)[4:9]))


class Rejected(unittest.TestCase):
    def assertFails(self, column, code, path="dates", text=""):
        with self.assertRaises(fiscalclock.FiscalclockError) as raised:
            CAL.locate_arrow(column)
        self.assertEqual((raised.exception.code, raised.exception.path), (code, path))
        self.assertIn(text, raised.exception.message)

    def test_timestamps(self):
        moment = dt.datetime(2024, 2, 3)
        for unit in ("s", "ms", "us", "ns"):
            self.assertFails(pa.array([moment], pa.timestamp(unit)), "TIMESTAMP_REJECTED")
        self.assertFails(pa.array([moment], pa.timestamp("us", "UTC")), "TIMESTAMP_REJECTED")
        self.assertFails(pa.array([], pa.timestamp("us")), "TIMESTAMP_REJECTED")
        self.assertFails(pl.Series([moment]), "TIMESTAMP_REJECTED")

    def test_other_types(self):
        for column in (
            pa.array([DATES[0]], pa.date64()),
            pa.array([1], pa.int32()),
            pa.array(["2024-02-03"]),
            pa.array([None]),
            date32(DATES).dictionary_encode(),
            pa.table({"d": date32(DATES)}),
            pl.DataFrame({"d": DATES}),
        ):
            self.assertFails(column, "INVALID_ARGUMENT")

    def test_not_arrow(self):
        for value in (None, "2024-02-03", DATES, DATES[0], Exports("__arrow_c_stream__", lambda: 1),
                      Exports("__arrow_c_array__", lambda: None), Exports("__arrow_c_array__", lambda: (1, 2))):
            self.assertFails(value, "INVALID_ARGUMENT")

    def test_a_consumed_capsule(self):
        capsule = pa.chunked_array([date32(DATES)]).__arrow_c_stream__()
        column = Exports("__arrow_c_stream__", lambda: capsule)
        self.assertEqual(rows(CAL.locate_arrow(column)), expected(CAL, DATES))
        self.assertFails(column, "INVALID_ARGUMENT")

    def test_the_first_bad_row_counts_every_chunk(self):
        good, early, late = date32(DATES), pa.array([None, -719162], pa.int32()), pa.array([2932896], pa.int32())
        self.assertFails(pa.chunked_array([good, early.cast(pa.date32()), good]), "OUT_OF_RANGE", "dates[7]")
        self.assertFails(pa.chunked_array([good, good, late.cast(pa.date32())]), "OUT_OF_RANGE", "dates[12]")

    def test_more_rows_than_one_call_takes(self):
        nulls = pa.nulls(10_000_000, pa.date32())
        one = pa.nulls(1, pa.date32())
        for column in (pa.concat_arrays([nulls, one]), pa.chunked_array([one, nulls])):
            self.assertFails(column, "INVALID_ARGUMENT", text="more than 10,000,000 rows")

    def test_days_outside_the_years_1_to_9999(self):
        for days in (-719163, 2932897, -(2**31), 2**31 - 1):
            self.assertFails(pa.array([0, days], pa.int32()).cast(pa.date32()), "OUT_OF_RANGE", "dates[1]")

    def test_an_exception_of_the_column_passes_through(self):
        def fail():
            raise LookupError("no such column")

        with self.assertRaisesRegex(LookupError, "no such column"):
            CAL.locate_arrow(Exports("__arrow_c_stream__", fail))

    def test_a_stream_that_fails(self):
        for at in ("schema", "next"):
            self.assertFails(FailingStream(at), "INVALID_ARGUMENT", text="the disk is full")


class FailingStream:
    """A C stream whose schema or first chunk fails with a message."""

    def __init__(self, at):
        failure = ctypes.create_string_buffer(b"the disk is full")

        def get_schema(_, out):
            if at == "schema":
                return 5
            pa.date32()._export_to_c(out)
            return 0

        def release(stream):
            ctypes.cast(stream, ctypes.POINTER(ctypes.c_void_p))[3] = None

        self.callbacks = (
            ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(get_schema),
            ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda _, out: 5),
            ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(lambda _: ctypes.addressof(failure)),
            ctypes.CFUNCTYPE(None, ctypes.c_void_p)(release),
        )
        self.struct = (ctypes.c_void_p * 5)(*(ctypes.cast(c, ctypes.c_void_p).value for c in self.callbacks), None)

    def __arrow_c_stream__(self, requested_schema=None):
        new = ctypes.pythonapi.PyCapsule_New
        new.restype, new.argtypes = ctypes.py_object, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
        return new(ctypes.addressof(self.struct), b"arrow_array_stream", None)


class Memory(unittest.TestCase):
    def assertReleased(self, memory):
        gc.collect()
        memory.append(0)  # BufferError while anything still holds the buffer.

    def test_the_input_is_released_before_the_call_returns(self):
        for chunked in (False, True):
            memory = bytearray(4 * 100)
            column = pa.Array.from_buffers(pa.date32(), 100, [None, pa.py_buffer(memory)])
            if chunked:
                column = pa.chunked_array([column])
            located = CAL.locate_arrow(column)
            del column
            self.assertReleased(memory)
            self.assertEqual(rows(located), expected(CAL, [dt.date(1970, 1, 1)] * 100))

    def test_the_input_is_released_after_an_error(self):
        memory = bytearray(b"\xff\xff\xff\x7f" * 10)
        column = pa.Array.from_buffers(pa.date32(), 10, [None, pa.py_buffer(memory)])
        with self.assertRaises(fiscalclock.FiscalclockError):
            CAL.locate_arrow(column)
        del column
        self.assertReleased(memory)

    def test_the_output_outlives_its_source_and_exports_again(self):
        located = CAL.locate_arrow(date32(DATES))
        first, second = pa.table(located), pl.DataFrame(located)
        week = first["week"]
        del located, first
        gc.collect()
        self.assertEqual(week.to_pylist(), [r["week"] for r in expected(CAL, DATES)])
        self.assertEqual(second.rows(named=True), expected(CAL, DATES))

    @unittest.skipUnless(os.path.exists("/proc/self/statm"), "reads Linux's /proc")
    def test_the_output_is_freed(self):
        column = pa.array(range(100_000), pa.int32()).cast(pa.date32())

        def use():
            located = CAL.locate_arrow(column)  # About 12 MB of buffers.
            located.__arrow_c_stream__()  # Never consumed.
            pa.RecordBatchReader.from_stream(located).read_next_batch()
            pa.table(located)["week"]  # One column moved out, the others not.

        def resident():
            gc.collect()
            return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")

        for _ in range(5):
            use()
        before = resident()
        for _ in range(40):
            use()
        self.assertLess(resident() - before, 100_000_000)


if __name__ == "__main__":
    unittest.main()
