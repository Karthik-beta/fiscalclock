# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Writes a Power BI TMDL script for a date dimension that fiscalclock exported as CSV.

The script defines the table FiscalDate: a Power Query step that reads the CSV,
column types, sort-by columns for the labels, one hierarchy per naming scheme,
and the date-table mark. It holds no calendar logic; every row comes from the CSV.

    python -I integrations/powerbi/make_tmdl.py fiscal_date.csv fiscal_date.tmdl
"""

import csv
import sys
from pathlib import Path

LEVELS = ("year", "quarter", "period", "week")
NUMBER_COLUMNS = {"year": "fiscal_year", "quarter": "quarter", "period": "period", "week": "week"}
# Power BI type, then Power Query type.
TYPES = {
    "date": ("dateTime", "type date"),
    "text": ("string", "type text"),
    "flag": ("boolean", "type logical"),
    "number": ("int64", "Int64.Type"),
}


def kind(column):
    if column == "date" or column.endswith(("_start", "_last_day")):
        return "date"
    if column == "calendar_id" or column.startswith("label_"):
        return "text"
    if column.endswith(("_has_extra_week", "_is_extra_week")):
        return "flag"
    return "number"


def m_text(value):
    """A Power Query string literal. `#(` starts an escape there, so it is escaped too."""
    return '"' + value.replace('"', '""').replace("#(", "#(#)(") + '"'


def tmdl(columns, csv_path):
    labels = [c for c in columns if c.startswith("label_")]
    lines = ["createOrReplace", "", "\ttable FiscalDate", "\t\tdataCategory: Time"]
    for name in columns:
        lines += ["", f"\t\tcolumn {name}", f"\t\t\tdataType: {TYPES[kind(name)][0]}"]
        if kind(name) == "date":
            lines.append("\t\t\tformatString: yyyy-mm-dd")
        if name == "date":
            lines.append("\t\t\tisKey")
        lines.append("\t\t\tsummarizeBy: none")
        if name in labels:
            lines.append(f"\t\t\tsortByColumn: {name.rsplit('_', 1)[1]}_seq")
        lines.append(f"\t\t\tsourceColumn: {name}")
    schemes = sorted({name[len("label_"):].rsplit("_", 1)[0] for name in labels})
    # A table cannot have a hierarchy and a column of one name, and Power BI ignores case.
    for scheme in schemes:
        if scheme.lower() in (c.lower() for c in columns):
            raise ValueError(f"naming scheme `{scheme}` has the name of a column, and its hierarchy cannot: rename the scheme")
    for scheme in schemes or [None]:
        lines += ["", f"\t\thierarchy {scheme or 'fiscal'}"]
        for level in LEVELS:
            label = f"label_{scheme}_{level}"
            column = label if label in labels else NUMBER_COLUMNS[level]
            lines += ["", f"\t\t\tlevel {level.title()}", f"\t\t\t\tcolumn: {column}"]
        lines += ["", "\t\t\tlevel Date", "\t\t\t\tcolumn: date"]
    types = ", ".join(f"{{{m_text(c)}, {TYPES[kind(c)][1]}}}" for c in columns)
    blanks = ", ".join(m_text(c) for c in labels)
    steps = [
        f"Source = Csv.Document(File.Contents({m_text(csv_path)}), "
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv])',
        "Named = Table.PromoteHeaders(Source, [PromoteAllScalars = true])",
        f'Blanks = Table.ReplaceValue(Named, "", null, Replacer.ReplaceValue, {{{blanks}}})',
        f'Typed = Table.TransformColumnTypes(Blanks, {{{types}}}, "en-US")',
    ]
    lines += ["", "\t\tpartition FiscalDate = m", "\t\t\tmode: import", "\t\t\tsource =", "\t\t\t\t\tlet"]
    lines += [f"\t\t\t\t\t\t{step}{',' if i < len(steps) - 1 else ''}" for i, step in enumerate(steps)]
    lines += ["\t\t\t\t\tin", "\t\t\t\t\t\tTyped"]
    return "\n".join(lines) + "\n"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: make_tmdl.py <export.csv> <out.tmdl>")
    source = Path(sys.argv[1]).resolve()
    with source.open(encoding="utf-8", newline="") as file:
        columns = next(csv.reader(file))
    try:
        script = tmdl(columns, str(source))
    except ValueError as error:
        sys.exit(str(error))
    Path(sys.argv[2]).write_text(script, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
