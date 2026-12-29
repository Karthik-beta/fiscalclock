// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Tests for the TypeScript layer: conversion, errors and timestamp rejection.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

import { FiscalCalendar, FiscalclockError, callJson, coreVersion, infer, inferJson, validate, validateJson } from "../dist/node.js";

const PACKAGE_VERSION = JSON.parse(readFileSync(new URL("../package.json", import.meta.url), "utf8")).version;

const NRF = {
  spec_version: 1,
  year: { type: "week_based", anchor: { edge: "end", month: 1, day: "last", rule: "nearest" } },
  week: { starts_on: "sunday", numbering: "contains_start" },
  subdivision: { type: "week_pattern", periods: [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], quarters: [3, 3, 3, 3], extra_week: { period: 12 } },
  naming: { default: "fy", schemes: { fy: { year_number: "start", templates: { year: "FY{yyyy}", quarter: "Q{q} FY{yyyy}" } } } },
};

const cal = new FiscalCalendar(NRF);

function plainDate(iso, tag = "Temporal.PlainDate") {
  return { [Symbol.toStringTag]: tag, toString: () => iso };
}

function assertError(fn, code, path) {
  assert.throws(fn, (e) => {
    assert.ok(e instanceof FiscalclockError, String(e));
    assert.equal(e.code, code);
    assert.equal(e.path, path);
    return true;
  });
}

test("object and text definitions give the same calendar", () => {
  assert.equal(new FiscalCalendar(JSON.stringify(NRF)).calendarId, cal.calendarId);
  assert.equal(coreVersion(), PACKAGE_VERSION);
});

test("the package exports the definition schema", () => {
  const schema = JSON.parse(readFileSync(new URL(import.meta.resolve("fiscalclock/definition-v1.schema.json")), "utf8"));
  assert.equal(schema.properties.spec_version.maximum, 1);
});

test("period, locate, format and parse", () => {
  const fy = cal.period("year", 2023);
  assert.deepEqual(
    [fy.start, fy.end_exclusive, fy.last_day, fy.days, fy.weeks, fy.has_extra_week],
    ["2023-01-29", "2024-02-04", "2024-02-03", 371, 53, true],
  );
  const here = cal.locate("2024-02-03");
  assert.equal(cal.format(here.quarter), "Q4 FY2023");
  assert.deepEqual(cal.parse("Q4 FY2023"), here.quarter);
  assert.deepEqual(cal.locate(plainDate("2024-02-03")), here);
});

test("navigation", () => {
  const q4 = cal.period("quarter", 2023, 4);
  assert.deepEqual(cal.shift(q4, 1), cal.period("quarter", 2024, 1));
  assert.deepEqual(cal.parent(q4), cal.period("year", 2023));
  assert.equal(cal.children(q4, "period").length, 3);
  assert.deepEqual(cal.years(2022, 2024).map((y) => y.year), [2022, 2023, 2024]);
});

test("callJson returns the core's JSON unchanged", () => {
  const args = '{"level":"quarter","year":2023,"index":4}';
  const expected =
    '{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true}';
  assert.equal(cal.callJson("period", args), expected);
  assert.equal(callJson(JSON.stringify(NRF), "period", args), expected);
});

test("callJson format returns the output the README shows", () => {
  const args = '{"period":{"level":"quarter","year":2023,"index":4}}';
  const expected = '{"label":"Q4 FY2023","scheme":"fy"}';
  assert.equal(cal.callJson("format", args), expected);
  assert.equal(callJson(JSON.stringify(NRF), "format", args), expected);
});

test("dimension and explain", () => {
  const rows = cal.dimension("2024-02-03", "2024-02-05");
  assert.deepEqual(rows.map((r) => r.fiscal_year), [2023, 2024]);
  assert.equal(cal.dimensionCsv("2024-02-03", "2024-02-05").split("\n").length, 4);
  assert.equal(cal.explain("2024-02-03").calendar_id, cal.calendarId);
});

test("overlapping, toDate and trailing", () => {
  const weeks = cal.overlapping("week", "2024-02-03", "2024-02-05");
  assert.deepEqual(weeks.map((w) => [w.year, w.index]), [[2023, 53], [2024, 1]]);
  const t = cal.toDate("quarter", "2024-02-03");
  assert.deepEqual([t.period.index, t.start, t.end_exclusive, t.days], [4, "2023-10-29", "2024-02-04", 98]);
  assert.deepEqual(cal.trailing("quarter", "2024-02-04", 2).map((q) => [q.year, q.index]), [[2023, 4], [2024, 1]]);
  assertError(() => cal.trailing("week", "2024-02-04", 0), "INVALID_ARGUMENT", "n");
  assertError(() => cal.toDate("week", new Date(Date.UTC(2024, 1, 3))), "TIMESTAMP_REJECTED", "date");
});

test("check", () => {
  const good = { label: "FY2023", start: "2023-01-29", end: "2024-02-03" };
  const out = cal.check(
    [
      { ...good, start: plainDate("2023-01-29"), revenue: 1n },
      { level: "quarter", year: 2023, index: 4, start: "2023-10-29", end: "2024-02-02" },
      { ...good, label: "nope" },
    ],
    "inclusive",
  );
  assert.deepEqual(out.rows.map((r) => r.status), ["match", "mismatch", "unknown"]);
  assert.equal(out.rows[1].period.last_day, "2024-02-03");
  assert.deepEqual(out.counts, { match: 1, mismatch: 1, unknown: 1, ambiguous: 0 });
  assert.equal(cal.check([good], "exclusive").counts.mismatch, 1);
  assertError(() => cal.check([good]), "INVALID_ARGUMENT", "ends");
  assertError(() => cal.check("FY2023", "inclusive"), "INVALID_ARGUMENT", "rows");
  assertError(() => cal.check([good, "FY2023"], "inclusive"), "INVALID_ARGUMENT", "rows[1]");
  assertError(() => cal.check([good, { ...good, end: "2024-02-30" }], "inclusive"), "INVALID_DATE", "rows[1].end");
  assertError(() => cal.check([{ label: "FY2023", start: "2023-01-29" }], "inclusive"), "INVALID_ARGUMENT", "rows[0].end");
  assertError(() => cal.check([{ ...good, start: new Date(Date.UTC(2023, 0, 29)) }], "inclusive"), "TIMESTAMP_REJECTED", "rows[0].start");
});

test("describe and infer", () => {
  assert.equal(cal.describe().calendar_id, cal.calendarId);
  assert.match(cal.describe().description, /January/);
  const out = infer(["2023-01-28", "2024-02-03"]);
  assert.deepEqual(out.candidates.map((c) => c.definition.year), [NRF.year]);
  assert.deepEqual(out.candidates[0].undetermined, ["naming", "subdivision"]);
  new FiscalCalendar(out.candidates[0].definition);
  assert.deepEqual(JSON.parse(inferJson('{"year_ends":["2023-01-28","2024-02-03"]}')), out);
  assertError(() => infer([]), "INVALID_ARGUMENT", "year_ends");
  assertError(() => infer("2023-01-28"), "INVALID_ARGUMENT", "year_ends");
  assertError(() => infer(["2023-01-28"], ["2023-02-30"]), "INVALID_DATE", "quarter_ends[0]");
  assertError(() => infer(["2023-01-28", new Date(Date.UTC(2024, 1, 3))]), "TIMESTAMP_REJECTED", "year_ends[1]");
});

test("invalid definitions throw with every error; validate does not throw", () => {
  const bad = structuredClone(NRF);
  bad.subdivision.periods = Array(12).fill(4);
  assertError(() => new FiscalCalendar(bad), "WEEKS_SUM_MISMATCH", "subdivision.periods");
  assert.deepEqual(validate(bad).errors, JSON.parse(validateJson(JSON.stringify(bad))).errors);
  assert.equal(validate(NRF).ok, true);
});

test("operation errors carry code and path", () => {
  assertError(() => cal.locate("2024-02-30"), "INVALID_DATE", "date");
});

test("Date objects are rejected with TIMESTAMP_REJECTED", () => {
  const d = new Date(Date.UTC(2024, 1, 3));
  assertError(() => cal.locate(d), "TIMESTAMP_REJECTED", "date");
  assertError(() => cal.explain(d), "TIMESTAMP_REJECTED", "date");
  assertError(() => cal.dimension(d, "2024-03-01"), "TIMESTAMP_REJECTED", "start");
  assertError(() => cal.dimensionCsv("2024-01-01", d), "TIMESTAMP_REJECTED", "end_exclusive");
});

test("a Date from another realm is rejected", () => {
  const foreign = vm.runInNewContext("new Date(0)");
  assert.ok(!(foreign instanceof Date));
  assertError(() => cal.locate(foreign), "TIMESTAMP_REJECTED", "date");
});

test("Temporal timestamp types are rejected", () => {
  for (const tag of ["Temporal.PlainDateTime", "Temporal.ZonedDateTime", "Temporal.Instant"]) {
    assertError(() => cal.locate(plainDate("2024-02-03", tag)), "TIMESTAMP_REJECTED", "date");
  }
});

test("the timestamp error is the same JSON as in every binding", () => {
  assert.throws(
    () => cal.locate(new Date(Date.UTC(2024, 1, 3))),
    (e) => {
      assert.deepEqual(e.errors, [
        {
          code: "TIMESTAMP_REJECTED",
          path: "date",
          message: "a timestamp was passed where a civil date (year, month, day) is expected",
          hint: "convert the timestamp to a date in the time zone you mean, then pass that date",
          details: null,
        },
      ]);
      return true;
    },
  );
});

test("values JSON cannot carry still produce a coded error", () => {
  for (const v of [10n, Symbol("x"), () => 1, undefined]) {
    assertError(() => cal.locate(v), "INVALID_ARGUMENT", "date");
  }
});

test("several validation errors are all reported", () => {
  const bad = structuredClone(NRF);
  bad.subdivision.periods = Array(12).fill(4);
  bad.week.starts_on = "sun";
  assert.throws(
    () => new FiscalCalendar(bad),
    (e) => {
      assert.ok(e instanceof FiscalclockError, String(e));
      assert.deepEqual(
        e.errors.map((x) => [x.code, x.path]),
        [
          ["WEEKS_SUM_MISMATCH", "subdivision.periods"],
          ["INVALID_VALUE", "week.starts_on"],
        ],
      );
      assert.deepEqual([e.code, e.path], ["WEEKS_SUM_MISMATCH", "subdivision.periods"]);
      assert.ok(e.message.endsWith("; and 1 more"), e.message);
      return true;
    },
  );
});

test("validateJson returns the core's JSON unchanged", () => {
  const bad = structuredClone(NRF);
  bad.subdivision.periods = Array(12).fill(4);
  for (const definition of [JSON.stringify(NRF), JSON.stringify(bad), "{"]) {
    assert.equal(validateJson(definition), callJson(definition, "validate", "{}"));
  }
});

test("parse throws AMBIGUOUS_LABEL with every candidate", () => {
  const two = new FiscalCalendar(readFileSync(new URL("../../../docs/examples/two-schemes.json", import.meta.url), "utf8"));
  assert.throws(
    () => two.parse("FY2023"),
    (e) => {
      assert.ok(e instanceof FiscalclockError, String(e));
      assert.deepEqual([e.code, e.path], ["AMBIGUOUS_LABEL", "label"]);
      assert.deepEqual(
        e.details.candidates.map((c) => [c.scheme, c.level, c.period.year]),
        [
          ["by_end", "year", 2022],
          ["by_start", "year", 2023],
        ],
      );
      assert.deepEqual(e.details, JSON.parse(two.callJson("parse", '{"label":"FY2023"}')).errors[0].details);
      return true;
    },
  );
});

test("a period as a plain object", () => {
  const q4 = cal.period("quarter", 2023, 4);
  const coordinates = { level: "quarter", year: 2023, index: 4 };
  assert.deepEqual(cal.shift(coordinates, 1), cal.shift(q4, 1));
  assert.deepEqual(cal.parent(coordinates), cal.parent(q4));
  assert.deepEqual(cal.children(coordinates, "period"), cal.children(q4, "period"));
  assert.equal(cal.format(coordinates), "Q4 FY2023");
  assert.equal(cal.format({ level: "year", year: 2023 }), "FY2023");
});

test("wrong argument types are INVALID_ARGUMENT at the argument", () => {
  const q4 = cal.period("quarter", 2023, 4);
  assertError(() => cal.period("quarter", "2023", 4), "INVALID_ARGUMENT", "year");
  assertError(() => cal.years("2022", 2024), "INVALID_ARGUMENT", "from");
  assertError(() => cal.shift(q4, "1"), "INVALID_ARGUMENT", "n");
  assertError(() => cal.parent(null), "INVALID_ARGUMENT", "period");
  assertError(() => cal.parse(2023), "INVALID_ARGUMENT", "label");
});

test("a BigInt year or n is a coded error at its path", () => {
  assertError(() => cal.period("quarter", 2023n, 4), "INVALID_ARGUMENT", "year");
  assertError(() => cal.shift(cal.period("quarter", 2023, 4), 1n), "INVALID_ARGUMENT", "n");
});

test("a period that is not an object is a coded error at period", () => {
  for (const v of [null, undefined, "Q4 FY2023", 7]) {
    assertError(() => cal.shift(v, 1), "INVALID_ARGUMENT", "period");
  }
});

test("a definition without a JSON form is INVALID_JSON", () => {
  const cyclic = structuredClone(NRF);
  cyclic.self = cyclic;
  for (const v of [undefined, 1n, Symbol("x"), () => 1, cyclic]) {
    assertError(() => new FiscalCalendar(v), "INVALID_JSON", "");
    assert.equal(validate(v).errors[0].code, "INVALID_JSON");
  }
  assertError(() => new FiscalCalendar({ ...NRF, spec_version: 1n }), "INVALID_TYPE", "spec_version");
});

test("lone surrogates are a coded error", () => {
  assertError(() => cal.parse("\ud800"), "INVALID_ARGUMENT", "");
  assertError(() => new FiscalCalendar({ ...NRF, spec_version: "\udfff" }), "INVALID_JSON", "");
});

// The soak runs weekly and on a release candidate; this finds a missing case on the pull request.
test("every public operation has a soak case", () => {
  const script = fileURLToPath(new URL("../scripts/soak.mjs", import.meta.url));
  const { status, stderr } = spawnSync(process.execPath, ["--expose-gc", script, "--check"], { encoding: "utf8" });
  assert.equal(status, 0, stderr);
});

test("real Temporal values, where the runtime has Temporal", { skip: typeof globalThis.Temporal === "undefined" && "no Temporal in this runtime" }, () => {
  const { Temporal } = globalThis;
  assert.deepEqual(cal.locate(Temporal.PlainDate.from("2024-02-03")), cal.locate("2024-02-03"));
  assertError(() => cal.locate(Temporal.PlainDateTime.from("2024-02-03T12:00")), "TIMESTAMP_REJECTED", "date");
  assertError(() => cal.locate(Temporal.ZonedDateTime.from("2024-02-03T12:00[UTC]")), "TIMESTAMP_REJECTED", "date");
  assertError(() => cal.locate(Temporal.Instant.from("2024-02-03T12:00Z")), "TIMESTAMP_REJECTED", "date");
});
