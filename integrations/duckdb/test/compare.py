# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Compares the extension with the fiscalclock command, which prints the core's output.

Usage: python -I compare.py <fiscalclock command> <fiscalclock.duckdb_extension>
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import duckdb

VECTORS = Path(__file__).resolve().parents[3] / "conformance" / "vectors"
# Ranges long enough to fill more than one DuckDB chunk (2,048 rows).
CALENDARS = {
    "NRF": ("oracle/dimension-nrf.json", "2017-01-29", "2031-02-02"),
    "Apple": ("oracle/dimension-columns-apple.json", "2016-09-25", "2030-09-29"),
    "Vishay": ("cited/vishay-10q-quarter-ends.json", "2018-01-01", "2032-01-01"),
}


def quote(text):
    return "'" + str(text).replace("'", "''") + "'"


def main(command, extension):
    db = duckdb.connect(config={"allow_unsigned_extensions": "true"})
    db.execute(f"LOAD {quote(Path(extension).resolve())}")
    print("DuckDB", duckdb.__version__)

    def one(sql):
        return db.execute(sql).fetchone()[0]

    with tempfile.TemporaryDirectory() as tmp:
        definition_file = Path(tmp) / "definition.json"
        for name, (vector, start, end) in CALENDARS.items():
            definition = json.dumps(json.loads((VECTORS / vector).read_text(encoding="utf-8"))["definition"])
            definition_file.write_text(definition, encoding="utf-8")

            def cli(*args):
                run = [command, args[0], "--definition", str(definition_file), *args[1:]]
                return subprocess.run(run, capture_output=True, check=True).stdout

            want = cli("dimension", "--start", start, "--end-exclusive", end, "--format", "csv")
            table = Path(tmp) / "table.csv"
            db.execute(f"COPY (SELECT * FROM fiscal_dimension({quote(definition)}, DATE '{start}', DATE '{end}'))"
                       f" TO {quote(table)} (FORMAT csv, HEADER)")
            got = table.read_bytes()
            lines = zip(got.split(b"\n"), want.split(b"\n"))
            difference = next((pair for pair in lines if pair[0] != pair[1]), "length")
            assert got == want, f"{name}: the table differs from dimension: {difference}"
            print(f"{name}: {want.count(10) - 1} rows match dimension")

            for day in (start, "2024-02-29"):
                got = one(f"SELECT fiscal_period_json({quote(definition)}, DATE '{day}')")
                located = cli("locate", "--args", json.dumps({"date": day})).decode()
                assert got in located and json.loads(got) == json.loads(located)["period"], (name, day, got, located)
            rows = db.execute(f"SELECT fiscal_period_json({quote(definition)}, d) IS NULL FROM"
                              f" (VALUES (DATE '{start}'), (NULL), (DATE '{start}')) t(d)").fetchall()
            assert rows == [(False,), (True,), (False,)], (name, rows)
            empty = one(f"SELECT count(*) FROM fiscal_dimension({quote(definition)}, DATE '{start}', DATE '{start}')")
            assert empty == 0, (name, empty)

            db.execute(f"SET VARIABLE fiscal = {quote(definition)}")
            for call, ends in [
                ("SELECT * FROM fiscal_dimension({}, DATE '2024-01-01', DATE '2027-01-01')", "ORDER BY date"),
                ("SELECT fiscal_period_json({}, DATE '2024-02-29')", ""),
            ]:
                literal = db.execute(f"{call.format(quote(definition))} {ends}").fetchall()
                variable = db.execute(f"{call.format('getvariable(\'fiscal\')')} {ends}").fetchall()
                assert literal and variable == literal, (name, call)

            got = one("SELECT fiscal_describe(getvariable('fiscal'))")
            assert got == json.loads(cli("describe"))["description"], (name, got)
            rows = db.execute(f"SELECT fiscal_describe(d) IS NULL FROM"
                              f" (VALUES ({quote(definition)}), (NULL), ({quote(definition)})) t(d)").fetchall()
            assert rows == [(False,), (True,), (False,)], (name, rows)

    for sql, code in [
        ("SELECT fiscal_period_json('{}', DATE '2024-01-01')", "MISSING_FIELD"),
        ("SELECT fiscal_describe('{}')", "MISSING_FIELD"),
        ("SELECT * FROM fiscal_dimension('{}', DATE '2024-01-01', DATE '2024-02-01')", "MISSING_FIELD"),
        (f"SELECT fiscal_period_json({quote(definition)}, DATE 'infinity')", "INVALID_DATE"),
    ]:
        try:
            db.execute(sql).fetchall()
        except duckdb.Error as error:
            assert code in str(error), (sql, str(error))
        else:
            raise AssertionError(f"no error: {sql}")
    print("errors carry the core's codes")


if __name__ == "__main__":
    main(*sys.argv[1:])
