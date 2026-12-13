# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from pathlib import Path

from fiscalclock import FiscalCalendar

cal = FiscalCalendar(Path("retail-4-5-4.json").read_text(encoding="utf-8"))

for period in cal.overlapping("quarter", "2023-12-01", "2024-03-01"):
    print(cal.format(period), period.start, period.end_exclusive)

so_far = cal.to_date("quarter", "2024-03-15")
print(cal.format(so_far.period), so_far.start, so_far.end_exclusive, so_far.days)

for period in cal.trailing("period", "2024-03-15", 3):
    print(cal.format(period), period.start, period.end_exclusive)
