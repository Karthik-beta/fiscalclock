// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// fast-check properties of the typed API over generated definitions (ADR-0040).
// No expected value is written down: each property relates two calls, such as
// parse and format, or the typed API and the core's JSON.

import assert from "node:assert/strict";
import { test } from "node:test";

import fc from "fast-check";

import { FiscalCalendar, callJson, validate } from "../dist/node.js";

// A fixed seed: every run tries the same cases, so CI cannot fail by chance.
// Keep a failing case as an `examples` entry of its property.
const CONFIG = { seed: 20261223, numRuns: 50 };

const PATTERNS = [
  [[4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], [3, 3, 3, 3]],
  [[4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5], [3, 3, 3, 3]],
  [[5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4], [3, 3, 3, 3]],
  [Array(13).fill(4), [3, 3, 3, 4]],
];
const TEMPLATES = { year: "FY{yyyy}", quarter: "Q{q} FY{yyyy}", period: "P{pp} FY{yyyy}", week: "W{ww} FY{yyyy}" };

const month = fc.integer({ min: 1, max: 12 });

const weekBased = fc
  .record({
    edge: fc.constantFrom("start", "end"),
    month,
    day: fc.oneof(fc.constant("last"), fc.integer({ min: 1, max: 28 })),
    rule: fc.constantFrom("last", "first", "nearest"),
    pattern: fc.constantFrom(...PATTERNS),
    extra: fc.nat({ max: 11 }),
  })
  .map(({ pattern: [periods, quarters], extra, ...anchor }) => ({
    year: { type: "week_based", anchor },
    subdivision: { type: "week_pattern", periods, quarters, extra_week: { period: extra + 1 } },
  }));

const fixedDate = fc
  .record({
    month,
    day: fc.integer({ min: 1, max: 31 }),
    shortMonth: fc.constantFrom("clamp", "next"),
    quarters: fc.constantFrom([3, 3, 3, 3], [1, 2, 3, 6], [12]),
  })
  .map(({ month, day, shortMonth, quarters }) => ({
    year: { type: "fixed_date", start: { month, day }, ...(day >= 29 ? { short_month: shortMonth } : {}) },
    subdivision: { type: "calendar_months", month_start_day: day, quarters },
  }));

const definitions = fc
  .record({
    shape: fc.oneof(weekBased, fixedDate),
    starts_on: fc.constantFrom("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
    year_number: fc.constantFrom("start", "end", "majority"),
  })
  .map(({ shape, starts_on, year_number }) => ({
    spec_version: 1,
    ...shape,
    week: { starts_on, numbering: "contains_start" },
    naming: { default: "fy", schemes: { fy: { year_number, templates: TEMPLATES } } },
  }));

const iso = (d) => d.toISOString().slice(0, 10);
const addDays = (day, n) => iso(new Date(Date.parse(day) + n * 86_400_000));

const dates = fc
  .date({ min: new Date("1900-01-01"), max: new Date("2200-12-31"), noInvalidDate: true })
  .map(iso);

// Validation refuses some combinations, for example a year numbering that
// would skip a number.
function calendar(definition) {
  fc.pre("ok" in validate(definition));
  return new FiscalCalendar(definition);
}

const levels = (loc) => [loc.year, loc.quarter, loc.period, loc.week];

test("parse inverts format", () => {
  fc.assert(
    fc.property(definitions, dates, (definition, date) => {
      const cal = calendar(definition);
      for (const period of levels(cal.locate(date))) assert.deepEqual(cal.parse(cal.format(period)), period);
    }),
    CONFIG,
  );
});

test("shift round trips", () => {
  fc.assert(
    fc.property(definitions, dates, fc.integer({ min: -120, max: 120 }), (definition, date, n) => {
      const cal = calendar(definition);
      for (const period of levels(cal.locate(date))) {
        const moved = cal.shift(period, n);
        assert.equal(moved.level, period.level);
        assert.deepEqual(cal.shift(moved, -n), period);
        assert.equal(cal.shift(period, 1).start, period.end_exclusive);
      }
    }),
    CONFIG,
  );
});

test("typed results equal the JSON", () => {
  fc.assert(
    fc.property(definitions, dates, fc.constantFrom("quarter", "period", "week"), (definition, date, level) => {
      const cal = calendar(definition);
      const text = JSON.stringify(definition);
      const location = cal.locate(date);
      const year = location.year.year;
      const period = location[level];
      const ref = { level, year: period.year, index: period.index };
      const end = addDays(date, 40);
      const span = { start: date, end_exclusive: end };
      const rows = [
        { label: cal.format(period), start: period.start, end: period.last_day },
        { ...ref, start: date, end: date },
      ];
      const cases = [
        ["locate", { date }, location],
        ["period", ref, cal.period(level, period.year, period.index)],
        ["shift", { period: ref, n: 3 }, cal.shift(period, 3)],
        ["parent", { period: ref }, cal.parent(period)],
        ["children", { period: { level: "year", year }, level }, cal.children(location.year, level)],
        ["years", { from: year, to: year + 2 }, cal.years(year, year + 2)],
        ["format", { period: ref }, { label: cal.format(period), scheme: "fy" }],
        ["parse", { label: cal.format(period) }, cal.parse(cal.format(period))],
        ["dimension", span, cal.dimension(date, end)],
        ["dimension_csv", span, cal.dimensionCsv(date, end)],
        ["overlapping", { level, ...span }, cal.overlapping(level, date, end)],
        ["to_date", { level, date }, cal.toDate(level, date)],
        ["trailing", { level, date, n: 5 }, cal.trailing(level, date, 5)],
        ["check", { ends: "inclusive", rows }, cal.check(rows, "inclusive")],
        ["explain", { date }, cal.explain(date)],
      ];
      for (const [op, args, typed] of cases) {
        const raw = cal.callJson(op, JSON.stringify(args));
        assert.equal(raw, callJson(text, op, JSON.stringify(args)), op);
        assert.deepEqual(typed, JSON.parse(raw), op);
      }
    }),
    CONFIG,
  );
});
