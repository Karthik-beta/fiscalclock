# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from pathlib import Path

from fiscalclock import FiscalCalendar, FiscalclockError

labels = FiscalCalendar(Path("short-year-labels.json").read_text(encoding="utf-8"))

try:
    labels.parse("FY26 Q3")
except FiscalclockError as error:
    print(error.code)
    for candidate in error.details["candidates"]:
        period = candidate["period"]
        print(candidate["scheme"], period["start"], period["last_day"])

cal = FiscalCalendar(Path("last-saturday-september.json").read_text(encoding="utf-8"))

quarter = cal.parse("Q1 FY23")
print(quarter.level, quarter.year, quarter.index, quarter.start, quarter.last_day)

try:
    cal.parse("q1 fy23")
except FiscalclockError as error:
    print(error.code)
