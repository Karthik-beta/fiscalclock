# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("4-4-5.json").read_text(encoding="utf-8"))

for year in cal.years(2021, 2023):
    weeks = [period.weeks for period in cal.children(year, "period")]
    print(cal.format(year), year.start, year.last_day, *weeks)
