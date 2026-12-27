// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Gate G: the output that the guides show agrees with the conformance vectors.
// test:examples proves that the code prints these `.out` files; this proves
// that the files are right, from values that fiscalclock did not produce. A
// cited vector holds only what its source states, so the vectors of the
// independent generator, for the same definition, supply the other dates.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { isDeepStrictEqual } from "node:util";

type Json = Record<string, any>;
const read = (path: string) => readFileSync(new URL(`../../../${path}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");
const json = (path: string): Json => JSON.parse(read(path));
const lines = (path: string) => read(`website/examples/${path}`).trimEnd().split("\n");

/** What the vector expects of one call. Fails when no case makes that call. */
function expected(vector: Json, op: string, args: Json) {
  const found = vector.cases.find((c: Json) => c.op === op && isDeepStrictEqual(c.args, args));
  assert.ok(found, `${vector.name} has no case for ${op} ${JSON.stringify(args)}`);
  return found.expect ?? found.expect_subset;
}

const calendars = {
  "retail-4-5-4.json": { cited: "nrf-53-week-years", oracle: "nrf-4-5-4", extraPeriod: 12 },
  "last-saturday-september.json": { cited: "apple-10q-2023-12-30", oracle: "apple-style", extraPeriod: 1 },
};
const nrf = json("conformance/vectors/oracle/nrf-4-5-4.json");
const apple = json("conformance/vectors/oracle/apple-style.json");

test("the guides' calendars are the cited ones, and the 53rd week is where the vectors put it", () => {
  const want: string[] = [];
  for (const [file, { cited: citedName, oracle: oracleName, extraPeriod }] of Object.entries(calendars)) {
    const cited = json(`conformance/vectors/cited/${citedName}.json`);
    const oracle = json(`conformance/vectors/oracle/${oracleName}.json`);
    assert.deepEqual(json(`docs/examples/${file}`), cited.definition);
    assert.deepEqual(oracle.definition, cited.definition);

    const year = expected(oracle, "period", { level: "year", year: 2023 });
    for (const [key, value] of Object.entries(expected(cited, "period", { level: "year", year: 2023 }))) assert.equal(year[key], value, `${citedName} ${key}`);
    const period = expected(oracle, "period", { level: "period", year: 2023, index: extraPeriod });
    assert.equal(period.has_extra_week, true);
    want.push(`${file} ${year.weeks} ${year.start} ${year.last_day}`, ` period ${extraPeriod} ${period.weeks} ${period.start} ${period.last_day}`);
  }
  for (const out of ["python/extra_week.out", "js/extra_week.out", "rust/src/bin/extra_week.out"]) assert.deepEqual(lines(out), want, out);
});

test("the quarters in the SQL guide are the vectors' quarters", () => {
  const want = [1, 2, 3, 4].map((index) => {
    const q = expected(nrf, "period", { level: "quarter", year: 2023, index });
    return [q.year, q.index, q.start, q.last_day, q.days].join(",");
  });
  assert.deepEqual(lines("sql/quarters.out"), want);
});

test("the exported rows in the guide to moving are the vectors' rows", () => {
  // That vector's definition has a second naming scheme, so it has another calendar_id and more label columns.
  const dimension = expected(json("conformance/vectors/oracle/dimension-nrf.json"), "dimension", { start: "2024-01-28", end_exclusive: "2024-02-07" });
  const { calendar_id } = expected(nrf, "validate", {});
  const [header, ...rows] = lines("python/dimension_csv.out").map((line) => line.split(","));
  assert.deepEqual(rows.map((row) => row[0]), ["2024-02-03", "2024-02-04"]);
  for (const row of rows) {
    const want = { ...dimension.find((r: Json) => r.date === row[0]), calendar_id };
    assert.deepEqual(row, header!.map((column) => String(want[column])));
  }
});

// The two readings of "FY26 Q3" come from an illustrative definition, which no vector covers.
test("the quarter in the labels guide is the vectors' quarter", () => {
  const quarter = expected(apple, "period", { level: "quarter", year: 2023, index: 1 });
  // Apple's 10-Q gives this quarter 14 weeks.
  assert.equal(quarter.weeks, expected(json("conformance/vectors/cited/apple-10q-2023-12-30.json"), "period", { level: "quarter", year: 2023, index: 1 }).weeks);
  for (const out of ["python/short_labels.out", "js/short_labels.out", "rust/src/bin/short_labels.out"])
    assert.ok(lines(out).includes(`quarter 2023 1 ${quarter.start} ${quarter.last_day}`), out);
});
