# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Eight threads share one calendar and get the results of a single-threaded run.

ADR-0040 asks for this test for the free-threaded wheel: on CPython 3.14t the
threads run without the GIL, which the test checks, so calls into the
extension overlap. On a build with the GIL it still runs, and checks the same.
"""

import datetime as dt
import sys
import sysconfig
import threading
import unittest

from fiscalclock import FiscalCalendar
from test_api import NRF

THREADS = 8
FIRST = dt.date(2019, 1, 1)
DAYS = 1500


def workload(cal, offset):
    """Every call of one run, starting at `offset` so that threads interleave different calls."""
    results = {}
    order = [(FIRST + dt.timedelta(days=(offset * 97 + k) % DAYS)) for k in range(DAYS)]
    for day in order:
        loc = cal.locate(day)
        results[("locate", day)] = loc
        results[("format", day)] = cal.format(loc.quarter)
        results[("parse", day)] = cal.parse(cal.format(loc.year))
        results[("shift", day)] = cal.shift(loc.period, 13)
        results[("explain", day)] = cal.call_json("explain", f'{{"date":"{day.isoformat()}"}}')
    for year in range(2019, 2023):
        start = cal.period("year", year).start
        results[("dimension_csv", year)] = cal.call_json(
            "dimension_csv", f'{{"start":"{start.isoformat()}","end_exclusive":"{(start + dt.timedelta(days=60)).isoformat()}"}}'
        )
    return results


class SharedCalendar(unittest.TestCase):
    def test_eight_threads_match_a_single_threaded_run(self):
        if sysconfig.get_config_var("Py_GIL_DISABLED"):
            # The module declares it does not need the GIL; if it did, importing
            # it would have turned the GIL back on and this test would prove little.
            self.assertFalse(sys._is_gil_enabled(), "the GIL is enabled on a free-threaded build")
        cal = FiscalCalendar(NRF)
        want = workload(cal, 0)
        barrier = threading.Barrier(THREADS)
        got = [None] * THREADS
        failures = []

        def run(i):
            try:
                barrier.wait()
                got[i] = workload(cal, i)
            except BaseException as e:  # reported below, from the main thread
                failures.append(e)

        threads = [threading.Thread(target=run, args=(i,)) for i in range(THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(failures, [])
        for i, result in enumerate(got):
            self.assertEqual(result, want, f"thread {i}")


if __name__ == "__main__":
    unittest.main()
