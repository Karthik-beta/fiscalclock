# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Checks a TMDL script from make_tmdl.py against the CSV export it reads.

Every column the script names must be in the export, and every label column
must have a sort-by column that orders it: one sort value for each label and one
label for each sort value. Power BI refuses a sort-by column otherwise. No
hierarchy may have the name of a column.
Standard library only.

    python -I integrations/powerbi/check.py fiscal_date.tmdl fiscal_date.csv
"""

import csv
import re
import sys
from pathlib import Path


def problems(script, header, rows):
    declared = re.findall(r"^\t\tcolumn (\w+)$", script, re.M)
    named = set(declared)
    named |= set(re.findall(r"^\t+(?:column|sortByColumn|sourceColumn): (\w+)$", script, re.M))
    # Power Query: the type list and the list of label columns.
    named |= set(re.findall(r'\{"(\w+)", (?:type \w+|Int64\.Type)\}', script))
    for names in re.findall(r"Replacer\.ReplaceValue, \{([^}]*)\}", script):
        named |= set(re.findall(r'"(\w+)"', names))
    found = [f"{name}: not a column of the export" for name in sorted(named - set(header))]
    found += [f"{name}: in the export, but not in the table" for name in header if name not in declared]
    taken = {name.lower() for name in header}
    for name in re.findall(r"^\t\thierarchy (\w+)$", script, re.M):
        if name.lower() in taken:
            found.append(f"{name}: a hierarchy with the name of a column")
    sort_by = dict(re.findall(r"^\t\tcolumn (\w+)$(?:\n\t\t\t.*)*?\n\t\t\tsortByColumn: (\w+)$", script, re.M))
    for label in (name for name in header if name.startswith("label_")):
        order = sort_by.get(label)
        if order not in header:
            found.append(f"{label}: no sort-by column in the export")
            continue
        pairs = {(row[label], row[order]) for row in rows}
        if len(pairs) != len({a for a, _ in pairs}):
            found.append(f"{label}: one label has several values of {order}; put the year in its template")
        if len(pairs) != len({b for _, b in pairs}):
            found.append(f"{label}: one value of {order} has several labels")
    return found


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: check.py <script.tmdl> <export.csv>")
    script = Path(sys.argv[1]).read_text(encoding="utf-8")
    with open(sys.argv[2], encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        rows = list(reader)
    found = problems(script, reader.fieldnames or [], rows)
    for line in found:
        print(line)
    if not found:
        print(f"{sys.argv[1]}: agrees with {len(rows)} rows")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
