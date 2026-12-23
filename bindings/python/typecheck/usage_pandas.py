# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Consumer-side type check of ``fiscalclock.pandas`` (ADR-0030, ADR-0052).

Separate from ``usage.py`` because it needs pandas and pandas-stubs. Not run:
CI type-checks it with ``mypy --strict``, as ``usage.py`` describes.
"""

from __future__ import annotations

import pandas as pd

from fiscalclock import FiscalCalendar
from fiscalclock.pandas import FiscalAccessor


def accessor(cal: FiscalCalendar, dates: pd.Series) -> None:
    frame: pd.DataFrame = FiscalAccessor(dates).dimension(cal)
    print(frame["fiscal_year"])

    FiscalAccessor(dates).dimension()  # type: ignore[call-arg]
    FiscalAccessor(dates).dimension("{}")  # type: ignore[arg-type]
    widened: int = FiscalAccessor(dates).dimension(cal)  # type: ignore[assignment]
    print(widened)
