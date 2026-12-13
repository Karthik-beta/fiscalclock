# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Oracle vectors for the example definitions in docs/examples/ that the website publishes as calendar tables.

Each file holds the example's definition unchanged and its fiscal years 2015 to 2035 from fiscal_oracle.py. The website's
build reads these year bounds to check the tables it writes with fiscalclock (website/src/lib/calendar-tables.ts), so the
website holds no calendar arithmetic of its own. Regenerating after an example changes keeps the two in step; check.py
fails while they differ.
"""

from __future__ import annotations

import json
from pathlib import Path

from fiscal_oracle import Calendar
from oracle_vectors import oracle_source
from vectorlib import case, validate_case, vector

EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "examples"
NAMES = ("april-march", "4-4-5", "retail-4-5-4")
FIRST_YEAR, LAST_YEAR = 2015, 2035


def example_vector(name: str) -> dict:
    defn = json.loads((EXAMPLES / f"{name}.json").read_text(encoding="utf-8"))
    cal = Calendar(defn)
    cases = [validate_case(defn), case(cal, "years", {"from": FIRST_YEAR, "to": LAST_YEAR})]
    desc = (
        f"The illustrative example definition docs/examples/{name}.json, unchanged, and its fiscal years {FIRST_YEAR} to "
        f"{LAST_YEAR}: the years of the calendar table that the website publishes for it."
    )
    return vector(f"docs-example-{name}", desc, oracle_source("fiscal_oracle.py years"), defn, cases)


def build() -> list[dict]:
    return [example_vector(n) for n in NAMES]


# The vector folders this module writes, read by generate.py.
OUTPUTS = {"oracle": build}
