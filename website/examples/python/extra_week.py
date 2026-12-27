# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from pathlib import Path

from fiscalclock import FiscalCalendar

for name in ("retail-4-5-4.json", "last-saturday-september.json"):
    cal = FiscalCalendar(Path(name).read_text(encoding="utf-8"))
    year = cal.period("year", 2023)
    print(name, year.weeks, year.start, year.last_day)
    for period in cal.children(year, "period"):
        if period.has_extra_week:
            print(" period", period.index, period.weeks, period.start, period.last_day)
