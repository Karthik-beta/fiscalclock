# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from datetime import date
from pathlib import Path

import pandas as pd
from fiscalclock import FiscalCalendar


def date_table(definition: str, start: str, end_exclusive: str) -> pd.DataFrame:
    """The date dimension, with datetime.date values in its date columns."""
    days = pd.DataFrame(FiscalCalendar(definition).dimension(start, end_exclusive))
    for column in days.columns:
        if column == "date" or column.endswith(("_start", "_last_day")):
            days[column] = days[column].map(date.fromisoformat)
    return days


days = date_table(Path("retail-4-5-4.json").read_text(encoding="utf-8"), "2024-02-03", "2024-02-05")
print(days[["date", "fiscal_year", "period", "week", "year_start", "label_nrf_week"]].to_string(index=False))
print(type(days["date"][0]).__name__, type(days["year_start"][0]).__name__)
