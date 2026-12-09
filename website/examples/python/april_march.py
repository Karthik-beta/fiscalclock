# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("april-march.json").read_text(encoding="utf-8"))

here = cal.locate("2025-06-30")
print(cal.format(here.year), "|", cal.format(here.quarter))

for quarter in cal.children(here.year, "quarter"):
    print(cal.format(quarter), quarter.start, quarter.last_day)
