# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
from datetime import date, timedelta

from fiscalclock import FiscalCalendar


def fiscal_columns(definition: str, day: date) -> dict:
    """The date dimension row of one day, as a Snowflake OBJECT."""
    return FiscalCalendar(definition).dimension(day, day + timedelta(days=1))[0]


if __name__ == "__main__":  # not run when Snowflake imports the file
    from pathlib import Path

    definition = Path("retail-4-5-4.json").read_text(encoding="utf-8")
    row = fiscal_columns(definition, date(2024, 2, 3))
    for column in ("date", "fiscal_year", "quarter", "period", "week", "label_nrf_week"):
        print(column, row[column])
