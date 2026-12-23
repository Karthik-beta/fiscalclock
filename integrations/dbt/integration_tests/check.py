# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Builds the dbt package on DuckDB and compares its table with `dimension`
(Gate G item 1) for the NRF, Apple and Vishay vectors and for the calendar in
the package's guide.

Needs .github/requirements/dbt.txt installed. Run with
``python -I integrations/dbt/integration_tests/check.py``.
"""

import datetime
import json
import subprocess
from pathlib import Path

import duckdb
import fiscalclock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
VECTORS = ["nrf-53-week-years", "apple-10q-2023-12-30", "vishay-10q-quarter-ends"]


def dbt(*args):
    subprocess.run(["dbt", *args, "--profiles-dir", "."], cwd=HERE, check=True)


def value(v):
    return v.isoformat() if isinstance(v, datetime.date) else v


def check(name, calendar, start, end_exclusive):
    rows = calendar.dimension(start, end_exclusive)
    # A year and quarter from the middle of the range, for the macros.
    middle = rows[len(rows) // 2]
    year, quarter = middle["fiscal_year"], middle["quarter"]
    seeds = HERE / "seeds"
    seeds.mkdir(exist_ok=True)
    csv = calendar.dimension_csv(start, end_exclusive)
    (seeds / "fiscalclock_dimension.csv").write_text(csv, encoding="utf-8", newline="")
    facts = "".join(f"{row['date']}\n" for row in rows)
    (seeds / "facts.csv").write_text("order_date\n" + facts, encoding="utf-8", newline="")
    dbt("build", "--full-refresh", "--vars", json.dumps({"fiscal_year": year, "quarter": quarter}))

    with duckdb.connect(str(HERE / "target" / "fiscalclock.duckdb"), read_only=True) as db:
        def query(sql):
            cursor = db.execute(sql)
            columns = [c[0] for c in cursor.description]
            return [dict(zip(columns, map(value, r))) for r in cursor.fetchall()]

        table = query("select * from fiscalclock_dates order by date")
        assert list(table[0]) == list(rows[0]), f"{name}: columns differ"
        assert len(table) == len(rows), f"{name}: {len(table)} rows, expected {len(rows)}"
        for got, want in zip(table, rows):
            # Types too, so that a boolean loaded as 1 does not pass.
            assert [(k, type(v), v) for k, v in got.items()] == [
                (k, type(v), v) for k, v in want.items()
            ], f"{name}: {got} != {want}"

        joined = query("select * from facts_joined order by order_date")
        assert [(r["order_date"], r["fiscal_year"], r["quarter"]) for r in joined] == [
            (r["date"], r["fiscal_year"], r["quarter"]) for r in rows
        ], f"{name}: join_dimension"
        for model, keep in [
            ("facts_in_year", lambda r: r["fiscal_year"] == year),
            ("facts_in_quarter", lambda r: (r["fiscal_year"], r["quarter"]) == (year, quarter)),
        ]:
            got = [r["order_date"] for r in query(f"select * from {model} order by order_date")]
            assert got == [r["date"] for r in rows if keep(r)], f"{name}: {model}"
    print(f"{name}: {len(rows)} rows equal dimension")
    return rows


def last_saturday_of_december(year):
    end = datetime.date(year, 12, 31)
    return end - datetime.timedelta(days=(end.weekday() - 5) % 7)


def main():
    dbt("deps")
    for name in VECTORS:
        vector = json.loads((ROOT / "conformance/vectors/cited" / f"{name}.json").read_text(encoding="utf-8"))
        calendar = fiscalclock.FiscalCalendar(vector["definition"])
        years = [case["args"]["year"] for case in vector["cases"] if "year" in case.get("args", {})]
        check(name, calendar, calendar.period("year", min(years)).start, calendar.period("year", max(years)).end_exclusive)

    # The guide (../README.md): FY2027 and FY2028 of the illustrative 4-4-5 calendar.
    definition = (ROOT / "docs/examples/4-4-5.json").read_text(encoding="utf-8")
    rows = check("guide 4-4-5", fiscalclock.FiscalCalendar(definition), "2026-12-27", "2028-12-31")
    # The guide's 53rd-week claim, checked without fiscalclock.
    days = (last_saturday_of_december(2028) - last_saturday_of_december(2027)).days
    assert days == 371
    extra = [r for r in rows if r["year_has_extra_week"]]
    assert {r["fiscal_year"] for r in extra} == {2028} and len(extra) == days
    assert [r["date"] for r in rows if r["week_is_extra_week"]] == [r["date"] for r in extra][-7:]


if __name__ == "__main__":
    main()
