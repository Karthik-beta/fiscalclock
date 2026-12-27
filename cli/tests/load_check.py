# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Loads the CLI's `dimension` exports into real engines and compares the rows
with its JSON rows (ADR-0044):

- the SQL output, with ``--create-table``, into SQLite (Python's sqlite3) and
  DuckDB, whose loaded rows must equal the JSON rows;
- the Parquet output, which the CLI writes itself, read back with pyarrow and
  with DuckDB: every value must equal the JSON rows and the CSV output, in one
  row group (none for an empty range), and every column must have the type
  ADR-0044 fixes (dates DATE, integers INT32, booleans, strings).

It runs every conformance vector's ``dimension`` case that succeeds, a
definition whose labels contain ``'``, and an empty range, a single day and a
53-week year of ``docs/examples/retail-4-5-4.json``. It also shows that SQLite rejects the
``DATE 'YYYY-MM-DD'`` literal, the reason the SQL output writes dates as
plain strings.

It also runs the website's date table guide: the commands in
``website/examples/sql/export.sh``, then ``duckdb.sql`` and, with ``--postgres``,
``postgres.sql`` with ``psql`` (the database that the ``PG*`` variables name),
each of which must print ``quarters.out``.

Run, from the repository root, after ``cargo build -p fiscalclock-cli``::

    uv run --no-project --with duckdb==2.0.1 --with pyarrow==26.0.1 python -I cli/tests/load_check.py target/debug/fiscalclock [--postgres]
"""

import csv
import datetime
import io
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

DUCKDB_VERSION = "2.0.1"
PYARROW_VERSION = "26.0.1"
ROOT = Path(__file__).resolve().parents[2]

QUOTES = {
    "spec_version": 1,
    "year": {"type": "fixed_date", "start": {"month": 4, "day": 1}},
    "week": {"starts_on": "monday", "numbering": "contains_start"},
    "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3]},
    "naming": {
        "default": "fy",
        "schemes": {
            "fy": {"year_number": "end", "century_pivot": 2069, "templates": {"year": "FY'{yy}", "quarter": "Q{q} FY'{yy} -- it's"}},
            "z": {"year_number": "start", "templates": {"week": "W{ww}; '{yyyy}'"}},
        },
    },
}


def cli(binary, definition, *args):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "definition.json"
        path.write_text(json.dumps(definition), encoding="utf-8")
        ran = subprocess.run([binary, "dimension", "--definition", path, *args], capture_output=True, check=False)
    if ran.returncode != 0:
        sys.exit(f"fiscalclock {' '.join(args)} exited {ran.returncode}: {ran.stderr.decode()}{ran.stdout[:500]!r}")
    return ran.stdout


def kind(name):
    """A column's type from its name, the rule in cli/src/lib.rs."""
    if name == "calendar_id" or name.startswith("label_"):
        return "VARCHAR"
    if name == "date" or name.endswith(("_start", "_last_day")):
        return "DATE"
    if name.endswith("extra_week"):
        return "BOOLEAN"
    return "INTEGER"


ARROW = {"VARCHAR": pa.string(), "DATE": pa.date32(), "BOOLEAN": pa.bool_(), "INTEGER": pa.int32()}


def as_csv(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return plain(value) if isinstance(value, datetime.date) else str(value)


def plain(value):
    return value.isoformat() if isinstance(value, datetime.date) else value


def compare(engine, name, want, got):
    if len(got) != len(want):
        sys.exit(f"{engine}, {name}: {len(got)} rows loaded, {len(want)} in the JSON")
    for number, (w, g) in enumerate(zip(want, got)):
        if list(w) != list(g) or [plain(v) for v in g.values()] != list(w.values()):
            sys.exit(f"{engine}, {name}, row {number}:\n  json:   {w}\n  loaded: {g}")


def check(binary, name, definition, start, end):
    dates = ["--start", start, "--end-exclusive", end]
    want = json.loads(cli(binary, definition, *dates))
    sql = cli(binary, definition, *dates, "--format", "sql", "--create-table").decode("utf-8")

    lite = sqlite3.connect(":memory:")
    lite.executescript(sql)
    cursor = lite.execute("SELECT * FROM fiscal_calendar")
    names = [c[0] for c in cursor.description]
    booleans = {k for k, v in (want[0] if want else {}).items() if isinstance(v, bool)}
    # SQLite stores TRUE and FALSE as 1 and 0.
    rows = [{k: (bool(v) if k in booleans else v) for k, v in zip(names, r)} for r in cursor]
    compare("SQLite", name, want, rows)

    duck = duckdb.connect()
    duck.execute(sql)
    types = {row[0]: row[1] for row in duck.execute("DESCRIBE fiscal_calendar").fetchall()}
    if not set(types.values()) <= {"DATE", "INTEGER", "BOOLEAN", "VARCHAR"}:
        sys.exit(f"DuckDB, {name}: unexpected column types {types}")
    result = duck.execute("SELECT * FROM fiscal_calendar")
    names = [c[0] for c in result.description]
    compare("DuckDB", name, want, [dict(zip(names, r)) for r in result.fetchall()])

    parquet = cli(binary, definition, *dates, "--format", "parquet")
    table = pq.ParquetFile(pa.BufferReader(parquet))
    if table.num_row_groups != (1 if want else 0):
        sys.exit(f"Parquet, {name}: {table.num_row_groups} row groups for {len(want)} rows")
    arrow = table.read()
    for field in arrow.schema:
        if field.type != ARROW[kind(field.name)] or field.nullable != field.name.startswith("label_"):
            sys.exit(f"Parquet, {name}: column {field.name} is {field.type}, nullable {field.nullable}")
    rows = arrow.to_pylist()
    compare("Parquet (pyarrow)", name, want, rows)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "days.parquet"
        path.write_bytes(parquet)
        result = duck.execute("SELECT * FROM read_parquet(?)", [str(path)])
        names = [c[0] for c in result.description]
        got = [dict(zip(names, r)) for r in result.fetchall()]
        types = duck.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]).fetchall()
    if names != [f.name for f in arrow.schema] or any(t[1] != kind(t[0]) for t in types):
        sys.exit(f"Parquet (DuckDB), {name}: columns {types}")
    compare("Parquet (DuckDB)", name, want, got)

    text = cli(binary, definition, *dates, "--format", "csv").decode("utf-8")
    lines = list(csv.reader(io.StringIO(text)))
    if lines[0] != [f.name for f in arrow.schema]:
        sys.exit(f"CSV, {name}: header {lines[0]}")
    for number, (line, row) in enumerate(zip(lines[1:], rows, strict=True)):
        if line != [as_csv(v) for v in row.values()]:
            sys.exit(f"CSV, {name}, row {number}:\n  csv:     {line}\n  parquet: {row}")
    return len(want)


def check_guide(binary, postgres):
    guide = ROOT / "website" / "examples" / "sql"
    want = (guide / "quarters.out").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copy(ROOT / "docs" / "examples" / "retail-4-5-4.json", tmp)
        for name in ("duckdb.sql", "postgres.sql"):
            shutil.copy(guide / name, tmp)
        # Each line is one command and a redirect, so no shell is needed.
        for line in (guide / "export.sh").read_text(encoding="utf-8").splitlines():
            if line.startswith("fiscalclock "):
                command, target = line.split(" > ")
                with open(tmp / target, "wb") as out:
                    subprocess.run([binary, *shlex.split(command)[1:]], cwd=tmp, stdout=out, check=True)
        before = os.getcwd()
        os.chdir(tmp)
        try:
            duck = duckdb.connect()
            rows = duck.execute((tmp / "duckdb.sql").read_text(encoding="utf-8")).fetchall()
            duck.close()
        finally:
            os.chdir(before)
        got = {"duckdb.sql": "".join(",".join(map(str, row)) + "\n" for row in rows)}
        if postgres:
            ran = subprocess.run(["psql", "-X", "-q", "--csv", "-t", "-v", "ON_ERROR_STOP=1", "-f", "postgres.sql"],
                                 cwd=tmp, capture_output=True, text=True, check=True)
            got["postgres.sql"] = ran.stdout
    for name, text in got.items():
        if text != want:
            sys.exit(f"{name} printed:\n{text}expected:\n{want}")
    print(f"the date table guide: {', '.join(got)} print quarters.out")


def main():
    if len(sys.argv) not in (2, 3) or sys.argv[2:] not in ([], ["--postgres"]):
        sys.exit(__doc__)
    if (duckdb.__version__, pa.__version__) != (DUCKDB_VERSION, PYARROW_VERSION):
        sys.exit(f"needs duckdb {DUCKDB_VERSION} and pyarrow {PYARROW_VERSION}, found {duckdb.__version__} and {pa.__version__}")
    binary = Path(sys.argv[1]).resolve()
    check_guide(binary, "--postgres" in sys.argv)
    try:
        sqlite3.connect(":memory:").execute("SELECT DATE '2024-01-01'")
        sys.exit("SQLite now accepts DATE '…' literals; the SQL output could use them (ADR-0044)")
    except sqlite3.OperationalError:
        pass
    total = check(binary, "quotes", QUOTES, "2024-03-25", "2026-04-08")
    retail = json.loads((ROOT / "docs" / "examples" / "retail-4-5-4.json").read_text(encoding="utf-8"))
    # An empty range, one day, and FY2023, a 53-week year.
    edges = [("2024-02-04", "2024-02-04", 0), ("2024-02-04", "2024-02-05", 1), ("2023-01-29", "2024-02-04", 371)]
    for start, end, days in edges:
        rows = check(binary, f"retail-4-5-4 {start}..{end}", retail, start, end)
        if rows != days:
            sys.exit(f"retail-4-5-4 {start}..{end}: {rows} rows, expected {days}")
        total += rows
    cases = 1 + len(edges)
    for path in sorted((ROOT / "conformance" / "vectors").rglob("*.json")):
        vector = json.loads(path.read_text(encoding="utf-8"))
        for case in vector["cases"]:
            if case["op"] == "dimension" and isinstance(case.get("expect"), list):
                args = case["args"]
                total += check(binary, path.stem, vector["definition"], args["start"], args["end_exclusive"])
                cases += 1
    print(f"{cases} ranges, {total} rows: SQLite, DuckDB, Parquet (pyarrow and DuckDB) and CSV match the JSON rows")


if __name__ == "__main__":
    main()
