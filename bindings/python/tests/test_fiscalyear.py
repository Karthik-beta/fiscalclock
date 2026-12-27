# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The examples in fiscalyear 0.4.0's documentation, against ``fiscalclock.compat.fiscalyear``.

Every expected value is the one fiscalyear prints, with a datetime written as
its date (ADR-0049), except where a comment says otherwise. fiscalyear is not
installed. Sources, at tag v0.4.0:
https://github.com/adamjstewart/fiscalyear/blob/v0.4.0/README.rst
https://github.com/adamjstewart/fiscalyear/blob/v0.4.0/docs/basic_usage.rst
https://github.com/adamjstewart/fiscalyear/blob/v0.4.0/docs/advanced_usage.rst
https://github.com/adamjstewart/fiscalyear/blob/v0.4.0/fiscalyear.py (docstrings)
"""

from __future__ import annotations

import datetime as dt
import unittest

from fiscalclock import FiscalclockError
from fiscalclock.compat import fiscalyear

# fiscalyear's default calendar.
fy = fiscalyear.calendar("previous", 10, 1)


class BasicUsage(unittest.TestCase):
    def test_year(self) -> None:
        a = fy.FiscalYear(2017)
        self.assertEqual(a.start, dt.date(2016, 10, 1))
        self.assertEqual(a.end, dt.date(2017, 9, 30))
        self.assertEqual(a.end_exclusive, dt.date(2017, 10, 1))
        self.assertIs(a.isleap, False)
        self.assertEqual(repr(a.start), "FiscalDate(2016, 10, 1)")

    def test_quarter(self) -> None:
        a = fy.FiscalYear(2017)
        self.assertEqual(a.q3.start, dt.date(2017, 4, 1))
        self.assertEqual(a.q3.end, dt.date(2017, 6, 30))
        b = fy.FiscalQuarter(2017, 3)
        self.assertEqual(b.start, dt.date(2017, 4, 1))
        self.assertEqual(b.end, dt.date(2017, 6, 30))
        self.assertTrue(a.q3 == b)
        self.assertIn(b, a)
        self.assertEqual(repr(b.next_fiscal_quarter), "FiscalQuarter(2017, 4)")

    def test_month(self) -> None:
        c = fy.FiscalMonth(2017, 9)
        self.assertEqual(c.start, dt.date(2017, 6, 1))
        self.assertEqual(c.end, dt.date(2017, 6, 30))
        self.assertIn(c, fy.FiscalYear(2017))
        self.assertIn(c, fy.FiscalQuarter(2017, 3))
        self.assertEqual(repr(c.next_fiscal_month), "FiscalMonth(2017, 10)")

    def test_day(self) -> None:
        d = fy.FiscalDay(2017, 250)
        # The documentation prints 6 June. Day 250 of a year starting on
        # 1 October 2016 is 249 days later, which is 7 June.
        self.assertEqual(dt.date(2016, 10, 1) + dt.timedelta(days=249), dt.date(2017, 6, 7))
        self.assertEqual(d.start, dt.date(2017, 6, 7))
        self.assertEqual(d.end, dt.date(2017, 6, 7))
        self.assertIn(d, fy.FiscalYear(2017))
        self.assertIn(d, fy.FiscalQuarter(2017, 3))
        self.assertIn(d, fy.FiscalMonth(2017, 9))
        self.assertEqual(repr(d.next_fiscal_day), "FiscalDay(2017, 251)")

    def test_datetime_example_as_a_date(self) -> None:
        # FiscalDateTime.now() returned 8 April 2017 at 20:30 in the example.
        e = fy.FiscalDate(2017, 4, 8)
        self.assertEqual(e.fiscal_year, 2017)
        self.assertEqual(e.fiscal_quarter, 3)
        self.assertEqual(repr(e.next_fiscal_quarter), "FiscalQuarter(2017, 4)")
        self.assertEqual(e.fiscal_month, 7)
        self.assertEqual(e.fiscal_day, 190)

    def test_date(self) -> None:
        f = fy.FiscalDate(2017, 4, 8)
        self.assertEqual(repr(f), "FiscalDate(2017, 4, 8)")
        self.assertEqual(f.fiscal_year, 2017)
        self.assertEqual(repr(f.prev_fiscal_year), "FiscalYear(2016)")


class AdvancedUsage(unittest.TestCase):
    def test_each_setting(self) -> None:
        self.assertEqual(fy.FiscalYear(2017).start.year, 2016)
        self.assertEqual(fiscalyear.calendar("same", 10, 1).FiscalYear(2017).start.year, 2017)
        self.assertEqual(fy.FiscalYear(2017).start.month, 10)
        self.assertEqual(fiscalyear.calendar("same", 4, 1).FiscalYear(2017).start.month, 4)
        self.assertEqual(fy.FiscalYear(2017).start.day, 1)
        self.assertEqual(fiscalyear.calendar("same", 4, 6).FiscalYear(2017).start.day, 6)

    def test_all_settings(self) -> None:
        a = fiscalyear.calendar("same", 4, 6).FiscalYear(2017)
        self.assertEqual(a.start, dt.date(2017, 4, 6))
        self.assertEqual(a.end, dt.date(2018, 4, 5))

    def test_a_second_calendar_does_not_change_the_first(self) -> None:
        a = fy.FiscalYear(2017)
        other = fiscalyear.calendar(start_year="previous", start_month=6, start_day=1)
        self.assertEqual(other.FiscalYear(2017).start, dt.date(2016, 6, 1))
        self.assertEqual(a.start, dt.date(2016, 10, 1))


class Docstrings(unittest.TestCase):
    def test_repr_and_str(self) -> None:
        cases = [
            (fy.FiscalYear(2017), "FiscalYear(2017)", "FY2017"),
            (fy.FiscalQuarter(2017, 3), "FiscalQuarter(2017, 3)", "FY2017 Q3"),
            (fy.FiscalMonth(2017, 1), "FiscalMonth(2017, 1)", "FY2017 FM1"),
            (fy.FiscalDay(2017, 1), "FiscalDay(2017, 1)", "FY2017 FD1"),
        ]
        for value, formal, informal in cases:
            self.assertEqual((repr(value), str(value)), (formal, informal))


class BeyondTheExamples(unittest.TestCase):
    def test_steps_cross_year_boundaries(self) -> None:
        self.assertEqual(fy.FiscalQuarter(2017, 1).prev_fiscal_quarter, fy.FiscalQuarter(2016, 4))
        self.assertEqual(fy.FiscalMonth(2017, 12).next_fiscal_month, fy.FiscalMonth(2018, 1))
        # FY2016 runs from 1 October 2015 to 30 September 2016, with 29 February 2016.
        self.assertEqual(fy.FiscalDay(2017, 1).prev_fiscal_day, fy.FiscalDay(2016, 366))
        self.assertEqual(fy.FiscalDay(2017, 365).next_fiscal_day, fy.FiscalDay(2018, 1))
        self.assertIs(fy.FiscalYear(2016).isleap, True)

    def test_start_day_past_the_end_of_a_month_is_clamped(self) -> None:
        month_end = fiscalyear.calendar("same", 1, 31)
        self.assertEqual(month_end.FiscalMonth(2017, 2).start, dt.date(2017, 2, 28))
        self.assertEqual(month_end.FiscalQuarter(2017, 2).start, dt.date(2017, 4, 30))

    def test_date_arithmetic_keeps_the_calendar(self) -> None:
        later = fy.FiscalDate(2017, 9, 30) + dt.timedelta(days=1)
        self.assertEqual(later.fiscal_year, 2018)

    def test_errors_are_value_errors_with_codes(self) -> None:
        cases = [
            lambda: fiscalyear.calendar("next", 10, 1),  # type: ignore[arg-type]
            lambda: fiscalyear.calendar("same", 2, 29),
            lambda: fy.FiscalQuarter(2017, 5),
            lambda: fy.FiscalMonth(2017, 13),
            lambda: fy.FiscalDay(2017, 366),
            lambda: fiscalyear.FiscalYear(2017),
        ]
        for case in cases:
            with self.assertRaises(FiscalclockError):
                case()

    def test_today_does_not_read_the_clock(self) -> None:
        with self.assertRaises(FiscalclockError) as caught:
            fy.FiscalDate.today()
        self.assertEqual(caught.exception.code, "INVALID_ARGUMENT")

    def test_timestamps_are_rejected(self) -> None:
        with self.assertRaises(FiscalclockError) as caught:
            dt.datetime(2017, 4, 8) in fy.FiscalYear(2017)
        self.assertEqual(caught.exception.code, "TIMESTAMP_REJECTED")


if __name__ == "__main__":
    unittest.main()
