# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Tests for the pandas accessor (ADR-0052). Skipped when pandas is absent.

Expected values are those of the cited conformance vector
``conformance/vectors/oracle/dimension-nrf.json``.
"""

import datetime as dt
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

from fiscalclock import FiscalCalendar, FiscalclockError

HAS_PANDAS = importlib.util.find_spec("pandas") is not None
if HAS_PANDAS:
    import pandas as pd

    import fiscalclock.pandas

VECTOR = Path(__file__).resolve().parents[3] / "conformance" / "vectors" / "oracle" / "dimension-nrf.json"


class Import(unittest.TestCase):
    def test_fiscalclock_does_not_import_pandas(self):
        code = "import sys, fiscalclock; sys.exit('pandas' in sys.modules)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code]).returncode, 0)


@unittest.skipUnless(HAS_PANDAS, "pandas is not installed")
class Accessor(unittest.TestCase):
    def setUp(self):
        vector = json.loads(VECTOR.read_text(encoding="utf-8"))
        self.cal = FiscalCalendar(vector["definition"])
        case = next(c for c in vector["cases"] if c["op"] == "dimension" and c["expect"])
        self.rows = case["expect"]

    def records(self, frame):
        return [{k: None if pd.isna(v) else v for k, v in r.items()} for r in frame.to_dict("records")]

    def test_rows_follow_the_index_and_repeat_and_skip_dates(self):
        picked = [self.rows[7], self.rows[0], None, self.rows[7]]
        dates = pd.Series(
            pd.to_datetime([r and r["date"] for r in picked]), index=[9, 3, 3, 1]
        )
        out = dates.fiscalclock.dimension(self.cal)
        self.assertEqual(list(out.index), [9, 3, 3, 1])
        self.assertEqual(list(out.columns), list(self.rows[0]))
        missing = dict.fromkeys(self.rows[0])
        self.assertEqual(self.records(out), [r or missing for r in picked])
        self.assertEqual(str(out["fiscal_year"].dtype), "Int64")
        self.assertEqual(str(out["year_has_extra_week"].dtype), "boolean")

    def test_date_objects(self):
        dates = pd.Series([dt.date.fromisoformat(r["date"]) for r in self.rows] + [None])
        out = dates.fiscalclock.dimension(self.cal)
        self.assertEqual(self.records(out)[:-1], self.rows)
        self.assertTrue(pd.isna(out["date"].iloc[-1]))

    def test_no_dates_keeps_the_columns(self):
        for values in ([], [pd.NaT, pd.NaT]):
            out = pd.Series(values, dtype="datetime64[s]").fiscalclock.dimension(self.cal)
            self.assertEqual(list(out.columns), list(self.rows[0]))
            self.assertEqual(len(out), len(values))
            self.assertTrue(out.isna().all().all())

    def assert_code(self, code, series):
        with self.assertRaises(FiscalclockError) as raised:
            series.fiscalclock.dimension(self.cal)
        self.assertEqual((raised.exception.code, raised.exception.path), (code, "date"))

    def test_timestamps_are_rejected(self):
        midnight = pd.Series(pd.to_datetime(["2024-02-03"]))
        for series in [
            midnight + pd.Timedelta("1ns"),
            midnight + pd.Timedelta("12h"),
            midnight.dt.tz_localize("UTC"),
            midnight.astype(object),
            pd.Series([dt.datetime(2024, 2, 3)], dtype=object),
        ]:
            self.assert_code("TIMESTAMP_REJECTED", series)

    def test_other_values_are_rejected(self):
        self.assert_code("INVALID_ARGUMENT", pd.Series(["2024-02-03"]))
        self.assert_code("INVALID_ARGUMENT", pd.Series([20240203]))

    def test_the_core_bounds_the_range(self):
        for values, code in [
            ([dt.date(1600, 1, 1), dt.date(2400, 1, 1)], "INVALID_ARGUMENT"),
            ([dt.date(9999, 12, 31)], "OUT_OF_RANGE"),
        ]:
            with self.assertRaises(FiscalclockError) as raised:
                pd.Series(values).fiscalclock.dimension(self.cal)
            self.assertEqual(raised.exception.code, code)


if __name__ == "__main__":
    unittest.main()
