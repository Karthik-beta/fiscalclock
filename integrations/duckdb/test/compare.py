# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Compares the extension with the fiscalclock command, which prints the core's output, and
replays the `dimension` and `locate` cases of conformance/cases.jsonl.

Usage: python -I compare.py <fiscalclock command> <fiscalclock.duckdb_extension>
       python -I compare.py --count    (how much of the cases the functions can express; no DuckDB)
"""

import json
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

CONFORMANCE = Path(__file__).resolve().parents[3] / "conformance"
VECTORS = CONFORMANCE / "vectors"
# Ranges long enough to fill more than one DuckDB chunk (2,048 rows).
CALENDARS = {
    "NRF": ("oracle/dimension-nrf.json", "2017-01-29", "2031-02-02"),
    "Apple": ("oracle/dimension-columns-apple.json", "2016-09-25", "2030-09-29"),
    "Vishay": ("cited/vishay-10q-quarter-ends.json", "2018-01-01", "2032-01-01"),
}


def quote(text):
    return "'" + str(text).replace("'", "''") + "'"

# What the replay must find in the stream. When the cases change, update these.
# "some fields": the case also expects a field that no function returns; each is
# listed below with its number of cases.
EXPECTED_CASES = {"dimension, every field": 51, "locate, every field": 1837, "locate, some fields": 1782}
EXPECTED_LEFT_OUT = {
    "quarter.has_extra_week": 774, "quarter.level": 774, "quarter.weeks": 774,
    "week.days": 774, "week.level": 774, "week.weeks": 774,
    "year.index": 1782, "year.level": 1782, "year.weeks": 234,
}

# The member of a locate result, apart from `period`, and the column of
# fiscal_dimension that holds the same value (spec/api-v1.md, `dimension`).
# `*.end_exclusive` is the day after the `last_day` column.
COLUMNS = {
    "date": "date",
    **{name: name for name in ("day_of_year", "day_of_quarter", "day_of_period", "day_of_week")},
    "year.year": "fiscal_year", "year.start": "year_start", "year.last_day": "year_last_day",
    "year.end_exclusive": "year_last_day", "year.days": "days_in_year", "year.weeks": "weeks_in_year",
    "year.has_extra_week": "year_has_extra_week",
    "quarter.year": "fiscal_year", "quarter.index": "quarter", "quarter.start": "quarter_start",
    "quarter.last_day": "quarter_last_day", "quarter.end_exclusive": "quarter_last_day",
    "quarter.days": "days_in_quarter",
    "week.year": "fiscal_year", "week.index": "week", "week.start": "week_start",
    "week.last_day": "week_last_day", "week.end_exclusive": "week_last_day",
    "week.has_extra_week": "week_is_extra_week",
}
ARGUMENTS = {"dimension": ("start", "end_exclusive"), "locate": ("date",)}


def literal(text):
    """A DATE if it holds exactly this text, else the text, which the core reads."""
    try:
        if date.fromisoformat(text).isoformat() == text:
            return f"DATE '{text}'"
    except ValueError:
        pass
    return quote(text)


def fields(value, path=""):
    if isinstance(value, dict):
        for key, member in value.items():
            yield from fields(member, f"{path}.{key}" if path else key)
    else:
        yield path, value


def plan(case):
    """Why no function can express a case (or None), the fields to compare with
    fiscal_dimension's columns, and the expected fields that nothing returns."""
    args = json.loads(case["args"])
    if set(args) != set(ARGUMENTS[case["op"]]):
        return "an argument the function does not have", [], []
    if not all(isinstance(value, str) for value in args.values()):
        return "an argument is not a string", [], []
    compared, left_out = [], []
    if case["op"] == "locate" and "expect_error" not in case:
        want = dict(case.get("expect", case.get("expect_subset")))
        want.pop("period", None)
        for name, value in fields(want):
            # weeks_in_year is never null, but a year's `weeks` can be.
            if name in COLUMNS and value is not None:
                compared.append((name, value))
            else:
                left_out.append(name)
    return None, compared, left_out


def count(cases):
    """The plan of the whole stream; fails if it is not what this file expects."""
    outcomes, left = Counter(), Counter()
    for case in cases:
        reason, _, left_out = plan(case)
        outcome = f"skipped: {reason}" if reason else "some fields" if left_out else "every field"
        outcomes[f"{case['op']}, {outcome}"] += 1
        left.update(left_out)
    for name, number in sorted(outcomes.items()):
        print(f"cases: {number:5} {name}")
    for name, number in sorted(left.items()):
        print(f"left out: {number:5} cases expect {name}")
    for op in ARGUMENTS:
        assert any(n for name, n in outcomes.items() if name.startswith(op) and "skipped" not in name), f"no {op} case ran"
    assert outcomes == EXPECTED_CASES, f"the numbers of cases changed: {dict(outcomes)}"
    assert left == EXPECTED_LEFT_OUT, f"the fields left out changed: {dict(left)}"


def same(want, got):
    """Equal as JSON: key order does not count, but true is not 1."""
    return json.dumps(want, sort_keys=True) == json.dumps(got, sort_keys=True)


def subset(want, got):
    if isinstance(want, dict):
        return isinstance(got, dict) and all(k in got and subset(v, got[k]) for k, v in want.items())
    return same(want, got)


def rows(db, definition, start, end):
    """fiscal_dimension's rows as the objects of `dimension`."""
    result = db.execute(f"SELECT * FROM fiscal_dimension({quote(definition)}, {literal(start)}, {literal(end)})")
    names = [column[0] for column in result.description]
    return [{n: v.isoformat() if isinstance(v, date) else v for n, v in zip(names, row)} for row in result.fetchall()]


def difference(db, case):
    """None if the extension gives what a case that plan() accepts expects."""
    import duckdb

    _, compared, _ = plan(case)
    definition, args = case["definition"], json.loads(case["args"])

    def period():
        sql = f"SELECT fiscal_period_json({quote(definition)}, {literal(args['date'])})"
        return json.loads(db.execute(sql).fetchone()[0])

    if "expect_error" in case:
        try:
            period() if case["op"] == "locate" else rows(db, definition, args["start"], args["end_exclusive"])
        except duckdb.Error as error:
            text = str(error)
            at = text.find('{"errors":')
            if at < 0:
                return f"not the core's errors: {text}"
            errors = json.JSONDecoder().raw_decode(text, at)[0]["errors"]
            want = case["expect_error"]
            if isinstance(want, list):
                pairs, complete = zip(want, errors), len(want) == len(errors)
            else:
                pairs, complete = zip([want], errors), bool(errors)
            matches = all(
                w["code"] == g["code"] and w["path"] == g["path"] and ("details" not in w or same(w["details"], g["details"]))
                for w, g in pairs
            )
            return None if complete and matches else f"other errors: {errors}"
        return "no error"
    if case["op"] == "dimension":
        got = rows(db, definition, args["start"], args["end_exclusive"])
        want = case.get("expect")
        assert want is not None, "a dimension case with expect_subset is not handled"
        if same(want, got):
            return None
        first = next((pair for pair in zip(want, got) if not same(*pair)), (len(want), len(got)))
        return f"rows differ: {first}"
    want = case.get("expect", case.get("expect_subset"))
    if "period" in want:
        got = period()
        if not (same if "expect" in case else subset)(want["period"], got):
            return f"period: {got}"
    if compared:
        day = args["date"]
        row = rows(db, definition, day, str(date.fromisoformat(day) + timedelta(days=1)))[0]
        for name, value in compared:
            got = row[COLUMNS[name]]
            if name.endswith(".end_exclusive"):
                got = (date.fromisoformat(got) + timedelta(days=1)).isoformat()
            if not same(value, got):
                return f"{name}: expected {value}, got {got}"
    return None


def replay(db, cases):
    import duckdb

    count(cases)
    failures, ran, passed = [], Counter(), {}
    for case in cases:
        if plan(case)[0]:
            continue
        ran[case["op"]] += 1
        try:
            found = difference(db, case)
        except duckdb.Error as error:
            found = str(error)
        if found:
            failures.append(f"{case['id']}: {found[:600]}")
        else:
            passed.setdefault((case["op"], "expect_error" in case), case)
    assert not failures, f"{len(failures)} cases differ:\n" + "\n".join(failures[:40])
    print(f"conformance: {dict(ran)} cases pass")

    # The replay can fail: each kind of case with a wrong expectation differs.
    assert len(passed) == 4, sorted(passed)
    for (op, is_error), case in passed.items():
        key = next(k for k in ("expect_error", "expect", "expect_subset") if k in case)
        want = json.loads(json.dumps(case[key]))
        if is_error:
            (want[0] if isinstance(want, list) else want)["code"] = "WRONG"
        elif op == "dimension":
            want[0]["day_of_year"] += 1
        else:
            if "period" in want:
                want["period"]["start"] = "0000-00-00"
            else:
                name = plan(case)[1][-1][0].split(".")
                (want if len(name) == 1 else want[name[0]])[name[-1]] = "wrong"
        assert difference(db, {**case, key: want}), f"{case['id']}: a wrong expectation passed"
    print("conformance: a wrong expectation fails for each kind of case")


def read_cases():
    with open(CONFORMANCE / "cases.jsonl", encoding="utf-8") as stream:
        return [case for case in map(json.loads, stream) if case["op"] in ARGUMENTS]


def main(command, extension):
    import duckdb  # not needed for --count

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

    # DuckDB's own cast drops a time of day, so the functions must see the text.
    assert one("SELECT CAST('2024-02-03 23:59' AS DATE)") == date(2024, 2, 3)

    d, day, next_day = quote(definition), "DATE '2024-02-29'", "DATE '2024-03-01'"
    timed, stamp = "'2024-02-29 23:59'", "TIMESTAMP '2024-02-29 23:59:00'"
    want = one(f"SELECT fiscal_period_json({d}, {day})")
    assert one(f"SELECT fiscal_period_json({d}, '2024-02-29')") == want
    assert one(f"SELECT fiscal_period_json({d}, t) FROM (VALUES ('2024-02-29')) v(t)") == want
    assert len(db.execute(f"SELECT * FROM fiscal_dimension({d}, '2024-02-29', '2024-03-01')").fetchall()) == 1
    # Planning a query computes no rows, so only running it reports a bad range.
    backwards = f"SELECT * FROM fiscal_dimension({d}, {next_day}, {day})"
    db.execute(f"EXPLAIN {backwards}").fetchall()

    for sql, code in [
        (backwards, "INVALID_ARGUMENT"),
        (f"SELECT fiscal_period_json({d}, {timed})", "INVALID_DATE"),
        (f"SELECT fiscal_period_json({d}, t) FROM (VALUES ({timed})) v(t)", "INVALID_DATE"),
        (f"SELECT fiscal_period_json({d}, {stamp})", "TIMESTAMP_REJECTED"),
        (f"SELECT fiscal_period_json({d}, t) FROM (VALUES ({stamp})) v(t)", "TIMESTAMP_REJECTED"),
        (f"SELECT fiscal_period_json({d}, CAST({stamp} AS TIMESTAMP_NS))", "TIMESTAMP_REJECTED"),
        (f"SELECT fiscal_period_json({d}, 20240229)", "INVALID_ARGUMENT"),
        (f"SELECT * FROM fiscal_dimension({d}, {timed}, {next_day})", "INVALID_DATE"),
        (f"SELECT * FROM fiscal_dimension({d}, {day}, {stamp})", "TIMESTAMP_REJECTED"),
        (f"SELECT * FROM fiscal_dimension(NULL, {day}, {next_day})", "INVALID_ARGUMENT"),
        (f"SELECT * FROM fiscal_dimension({d}, NULL, {next_day})", "INVALID_ARGUMENT"),
        (f"SELECT * FROM fiscal_dimension({d}, {day}, NULL)", "INVALID_ARGUMENT"),
        (f"SELECT * FROM fiscal_dimension({d} || chr(0) || 'x', {day}, {next_day})", "INVALID_JSON"),
        (f"SELECT * FROM fiscal_dimension({d}, '2024-02-29' || chr(0), {next_day})", "INVALID_DATE"),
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
    replay(db, read_cases())


if __name__ == "__main__":
    if sys.argv[1:] == ["--count"]:
        count(read_cases())
    else:
        main(*sys.argv[1:])
