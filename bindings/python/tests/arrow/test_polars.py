# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""``fiscalclock.polars`` against the per-value API (ADR-0057)."""

import datetime as dt
import pickle
import subprocess
import sys
import unittest

import polars as pl
from test_arrow import CAL, COLUMNS, DATES, conformance_dates, expected

import fiscalclock.polars
from fiscalclock import FiscalclockError

ENGINES = ("in-memory", "streaming")


def lazy(cal, dates):
    """The query for every column of every date."""
    frame = pl.LazyFrame({"d": dates}, schema={"d": pl.Date})
    return frame.select(pl.col("d").fiscalclock.locate(cal)).unnest("d")


class Namespace(unittest.TestCase):
    def test_fiscalclock_does_not_import_polars(self):
        code = "import sys, fiscalclock; sys.exit('polars' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code]).returncode, 0)

    def test_every_conformance_case(self):
        located = failed = 0
        for cal, good, bad in conformance_dates():
            want = expected(cal, good)
            series = pl.Series("d", good, dtype=pl.Date)
            self.assertEqual(series.fiscalclock.locate(cal).rows(named=True), want)
            for engine in ENGINES:
                self.assertEqual(lazy(cal, good).collect(engine=engine).rows(named=True), want)
            for date, error in bad:
                with self.assertRaises(FiscalclockError) as raised:
                    pl.Series([None, date], dtype=pl.Date).fiscalclock.locate(cal)
                self.assertEqual(raised.exception.errors, [{**error, "path": "dates[1]"}])
                for engine in ENGINES:
                    self.assertLazyFails(cal, [None, date], error["code"], engine)
            located += len(good)
            failed += len(bad)
        self.assertGreater(located, 3000)
        self.assertGreater(failed, 0)

    def assertLazyFails(self, cal, dates, code, engine):
        with self.assertRaises(FiscalclockError) as raised:
            lazy(cal, dates).collect(engine=engine)
        self.assertRebuilt(raised.exception, code)

    def assertRebuilt(self, error, code):
        # Polars may rebuild an exception from its text to add context. The code
        # has to survive that.
        self.assertEqual((error.code, error.errors[0]["code"]), (code, code))
        self.assertTrue(str(error).startswith(f"{code} at dates"), str(error))
        self.assertEqual(pickle.loads(pickle.dumps(error)).errors, error.errors)

    def test_nulls_and_no_dates(self):
        for dates in (DATES, [None] * 9, []):
            want = expected(CAL, dates)
            frame = pl.Series(dates, dtype=pl.Date).fiscalclock.locate(CAL)
            self.assertEqual((frame.columns, frame.rows(named=True)), (COLUMNS, want))
            query = lazy(CAL, dates)
            self.assertEqual(query.collect_schema(), frame.schema)
            for engine in ENGINES:
                got = query.collect(engine=engine)
                self.assertEqual((got.schema, got.rows(named=True)), (frame.schema, want))

    def test_an_expression_keeps_its_name_and_gives_fields(self):
        frame = pl.DataFrame({"sold_on": DATES, "row": range(len(DATES))})
        at = pl.col("sold_on").fiscalclock.locate(CAL)
        want = expected(CAL, DATES)
        self.assertEqual(frame.select(at).columns, ["sold_on"])
        weeks = frame.with_columns(at.struct.field("week"))
        self.assertEqual(weeks["week"].to_list(), [r["week"] for r in want])
        # In a filter, a group and a frame of several chunks.
        kept = frame.lazy().filter(at.struct.field("week") == 53).collect()
        self.assertEqual(kept["row"].to_list(), [i for i, r in enumerate(want) if r["week"] == 53])
        grouped = frame.group_by("row", maintain_order=True).agg(at.struct.field("fiscal_year").first())
        self.assertEqual(grouped["fiscal_year"].to_list(), [r["fiscal_year"] for r in want])
        twice = pl.concat([frame, frame], rechunk=False)
        self.assertEqual(twice.select(at).unnest("sold_on").rows(named=True), want * 2)

    def test_other_types(self):
        moment = dt.datetime(2024, 2, 3)
        for series, code in (
            (pl.Series([moment]), "TIMESTAMP_REJECTED"),
            (pl.Series([moment]).dt.replace_time_zone("UTC"), "TIMESTAMP_REJECTED"),
            (pl.Series(["2024-02-03"]), "INVALID_ARGUMENT"),
            (pl.Series([20240203]), "INVALID_ARGUMENT"),
            (pl.Series([None]), "INVALID_ARGUMENT"),
        ):
            with self.assertRaises(FiscalclockError) as raised:
                series.fiscalclock.locate(CAL)
            self.assertEqual((raised.exception.code, raised.exception.path), (code, "dates"))
            query = series.to_frame("d").lazy().select(pl.col("d").fiscalclock.locate(CAL))
            for engine in ENGINES:
                with self.assertRaises(FiscalclockError) as raised:
                    query.collect(engine=engine)
                self.assertRebuilt(raised.exception, code)


if __name__ == "__main__":
    unittest.main()
