# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Exports three definitions with the installed fiscalclock, makes a TMDL script
for each and checks it. With an argument, keeps the files in that folder.

    python -I integrations/powerbi/test.py [folder]
"""

import csv
import io
import sys
import tempfile
from pathlib import Path

import fiscalclock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # -I leaves the script's folder off the path.
from check import problems  # noqa: E402
from make_tmdl import tmdl  # noqa: E402

EXAMPLES = HERE.parents[1] / "docs" / "examples"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for name in ("retail-4-5-4", "4-4-5", "two-schemes"):
        definition = (EXAMPLES / f"{name}.json").read_text(encoding="utf-8")
        text = fiscalclock.FiscalCalendar(definition).dimension_csv("2022-01-01", "2028-01-01")
        source = out / f"{name}.csv"
        source.write_text(text, encoding="utf-8", newline="")
        reader = csv.DictReader(io.StringIO(text))
        header, rows = reader.fieldnames, list(reader)
        script = tmdl(header, str(source))
        (out / f"{name}.tmdl").write_text(script, encoding="utf-8", newline="\n")
        assert problems(script, header, rows) == [], problems(script, header, rows)
        print(f"{name}: {len(rows)} rows, {len(header)} columns")

    # The check must fail on what it is there for (the last definition above).
    wrong_sort = script.replace("sortByColumn: year_seq", "sortByColumn: day_of_week", 1)
    assert any("several values" in p for p in problems(wrong_sort, header, rows))
    wrong_name = script.replace("column: quarter\n", "column: quartr\n")
    assert any(p.startswith("quartr:") for p in problems(wrong_name, header, rows))
    clash = script.replace("hierarchy ", "hierarchy Week\n\t\thierarchy ", 1)
    assert any(p.startswith("Week:") for p in problems(clash, header, rows))
    for scheme in ("date", "week"):
        try:
            tmdl([*header, f"label_{scheme}_year"], "x.csv")
        except ValueError as error:
            assert f"`{scheme}`" in str(error)
        else:
            raise AssertionError(f"a naming scheme called {scheme} must be refused")
    print(f"files in {out}")


if __name__ == "__main__":
    main()
