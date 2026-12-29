// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Memory soak of the npm package: ADR-0040 Gate G.
//
// Every operation is called --calls times (default 1,000,000), successful and
// failing calls in turn, each operation in a fresh process. Memory is sampled
// after --warmup calls (default 10,000) and after the last one, and must not
// grow by more than TOLERANCE. Run after `npm run build`:
//
//   node --expose-gc scripts/soak.mjs [--calls=N] [--group=NAME]
//
// --check only checks that every operation has a case; `npm test` runs that.
//
// What each measure can and cannot catch:
//   wasm  memory.buffer.byteLength, the WebAssembly linear memory. It holds all
//         Rust allocations and never shrinks; it grows in 64 KiB pages, so a
//         leak that fits in memory already free inside it does not show, which
//         a leak of a few bytes a call over 990,000 calls cannot.
//   heap  V8's used heap after garbage collection: JavaScript objects the
//         TypeScript layer keeps. It does not include linear memory.
//
// Every BATCH calls the script collects garbage and yields to the event loop,
// because a FiscalCalendar's Rust memory is freed by a FinalizationRegistry,
// which runs only then. So this soak says nothing about a synchronous loop
// that builds calendars without ever yielding.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { setImmediate as yieldToEventLoop } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

import * as api from "../dist/node.js";
import { initSync } from "../dist/wasm/fiscalclock_wasm.js";

const { FiscalCalendar, FiscalclockError } = api;
// The module is already loaded, so this returns its exports.
const { memory } = initSync();
const BATCH = 1_000;

// The most each measure may grow between the two samples.
const TOLERANCE = {
  wasm: 0, // Gate G: no growth
  heap: 2 * 1024 * 1024, // compiled code and inline caches vary; a leak of 3 bytes a call exceeds this
};

const growth = (before, after) => Object.keys(before).filter((name) => after[name] - before[name] > TOLERANCE[name]);

async function collect() {
  for (let i = 0; i < 3; i++) {
    globalThis.gc();
    await yieldToEventLoop();
  }
}

async function sample() {
  await collect();
  return { wasm: memory.buffer.byteLength, heap: process.memoryUsage().heapUsed };
}

async function run(thunks, first, end) {
  for (let i = first; i < end; i++) {
    try {
      thunks[i % thunks.length]();
    } catch (e) {
      if (!(e instanceof FiscalclockError)) throw e;
    }
    if (i % BATCH === BATCH - 1) await collect();
  }
}

async function soak(thunks, calls, warmup) {
  await run(thunks, 0, warmup);
  const before = await sample();
  await run(thunks, warmup, calls);
  const after = await sample();
  const report = Object.keys(before).map((k) => `${k} ${after[k] >= before[k] ? "+" : ""}${after[k] - before[k]}`);
  return { grew: growth(before, after), report: report.join(", ") };
}

function failed(thunk) {
  let out;
  try {
    out = thunk();
  } catch (e) {
    if (e instanceof FiscalclockError) return true;
    throw e;
  }
  if (typeof out === "string") return out.startsWith('{"errors"');
  return out !== null && typeof out === "object" && "errors" in out;
}

const example = (name) => readFileSync(new URL(`../../../docs/examples/${name}.json`, import.meta.url), "utf8");

// For each public operation, its successful and its failing calls.
function buildCases() {
  const retail = example("retail-4-5-4");
  // A fixed-date year validates fastest, which matters where validation is the call.
  const simple = example("april-march");
  const object = JSON.parse(simple);
  const cal = new FiscalCalendar(retail);
  const quarter = cal.period("quarter", 2023, 4);
  const year = cal.period("year", 2023);
  const [day, start, end] = ["2024-02-03", "2024-01-29", "2024-02-05"];
  const goodArgs = '{"date":"2024-02-03"}';
  const ends = ["2024-03-31", "2025-03-31"];
  const endsText = JSON.stringify({ year_ends: ends });
  // A match, a mismatch and an unknown label.
  const rows = [
    { label: "FY2023 Q4", start: "2023-10-29", end: "2024-02-03" },
    { label: "FY2023 Q4", start: "2023-10-29", end: "2024-01-27" },
    { label: "nonsense", start: "2023-10-29", end: "2024-02-03" },
  ];
  return {
    coreVersion: [[() => api.coreVersion()], []],
    validate: [[() => api.validate(object)], [() => api.validate("{}"), () => api.validate("not json")]],
    validateJson: [[() => api.validateJson(simple)], [() => api.validateJson("{}")]],
    callJson: [
      [() => api.callJson(simple, "locate", goodArgs)],
      [() => api.callJson("{}", "locate", goodArgs), () => api.callJson(simple, "nope", "{}")],
    ],
    infer: [[() => api.infer(ends)], [() => api.infer([]), () => api.infer(["bad"])]],
    inferJson: [[() => api.inferJson(endsText)], [() => api.inferJson("{}")]],
    FiscalCalendar: [
      [() => new FiscalCalendar(simple), () => new FiscalCalendar(object)],
      [() => new FiscalCalendar("{}"), () => new FiscalCalendar("not json")],
    ],
    "FiscalCalendar.calendarId": [[() => cal.calendarId], []],
    "FiscalCalendar.canonicalJson": [[() => cal.canonicalJson], []],
    "FiscalCalendar.callJson": [
      [() => cal.callJson("locate", goodArgs), () => cal.callJson("validate", "{}")],
      [() => cal.callJson("nope", "{}"), () => cal.callJson("locate", "not json")],
    ],
    "FiscalCalendar.locate": [[() => cal.locate(day)], [() => cal.locate("2024-02-30"), () => cal.locate(new Date(0))]],
    "FiscalCalendar.period": [[() => cal.period("quarter", 2023, 4)], [() => cal.period("quarter", 2023, 9)]],
    "FiscalCalendar.shift": [[() => cal.shift(quarter, 1)], [() => cal.shift(quarter, 1e9)]],
    "FiscalCalendar.parent": [[() => cal.parent(quarter)], [() => cal.parent(year)]],
    "FiscalCalendar.children": [[() => cal.children(quarter, "period")], [() => cal.children(quarter, "year")]],
    "FiscalCalendar.years": [[() => cal.years(2023, 2024)], [() => cal.years(2025, 2024)]],
    "FiscalCalendar.format": [[() => cal.format(quarter)], [() => cal.format(quarter, "nope")]],
    "FiscalCalendar.parse": [[() => cal.parse("FY2023 Q4")], [() => cal.parse("nonsense")]],
    // One week of rows keeps a million calls feasible.
    "FiscalCalendar.dimension": [[() => cal.dimension(start, end)], [() => cal.dimension(end, start)]],
    "FiscalCalendar.dimensionCsv": [[() => cal.dimensionCsv(start, end)], [() => cal.dimensionCsv(end, start)]],
    "FiscalCalendar.overlapping": [
      [() => cal.overlapping("period", start, end)],
      [() => cal.overlapping("period", end, start)],
    ],
    "FiscalCalendar.toDate": [[() => cal.toDate("quarter", day)], [() => cal.toDate("quarter", "bad")]],
    "FiscalCalendar.trailing": [[() => cal.trailing("period", day, 3)], [() => cal.trailing("period", day, 0)]],
    "FiscalCalendar.check": [
      [() => cal.check(rows, "inclusive")],
      [() => cal.check(rows, "nope"), () => cal.check([{ label: "FY2023" }], "inclusive")],
    ],
    "FiscalCalendar.explain": [[() => cal.explain(day)], [() => cal.explain("bad")]],
    // describe takes no arguments, so the typed method cannot fail.
    "FiscalCalendar.describe": [[() => cal.describe()], [() => cal.callJson("describe", "not json")]],
  };
}

// The groups that run as separate CI jobs: the operations that validate a
// definition or try several are much slower. Everything else is "core".
const GROUPS = {
  validate: ["validate", "validateJson", "callJson", "FiscalCalendar"],
  infer: ["infer", "inferJson"],
};
const groupOf = (name) => Object.keys(GROUPS).find((g) => GROUPS[g].includes(name)) ?? "core";
const snake = (name) => name.replace(/[A-Z]/g, (c) => `_${c.toLowerCase()}`);

// Fails if the package or the spec has an operation with no case.
function checkComplete(cases) {
  const functions = Object.keys(api).filter((n) => typeof api[n] === "function" && n !== "FiscalclockError");
  const members = Object.getOwnPropertyNames(FiscalCalendar.prototype).filter((n) => n !== "constructor");
  const publicNames = [...functions, ...members.map((n) => `FiscalCalendar.${n}`)];
  assert.deepEqual(Object.keys(cases).sort(), publicNames.sort(), "every public operation needs a soak case");
  const spec = readFileSync(new URL("../../../spec/api-v1.md", import.meta.url), "utf8").replaceAll("\r\n", "\n");
  const table = spec.split("\n## Operations\n")[1].split("\n\nArgument keys")[0];
  const operations = [...table.matchAll(/^\| `(\w+)` \|/gm)].map((m) => m[1]);
  const covered = new Set(Object.keys(cases).map((n) => snake(n.replace("FiscalCalendar.", ""))));
  assert.ok(operations.length > 0);
  assert.deepEqual(operations.filter((op) => !covered.has(op)), [], "spec operations with no soak case");
}

// The growth check must fail on deliberate leaks.
async function selfTest() {
  const simple = example("april-march");
  let kept = [];
  let { grew } = await soak([() => kept.push(new FiscalCalendar(simple))], 5_000, 500);
  assert.ok(grew.includes("wasm"), `self-test: a linear memory leak was not seen: ${grew}`);
  kept = [];
  ({ grew } = await soak([() => kept.push(new Array(128).fill(0))], 20_000, 1_000));
  assert.ok(grew.includes("heap"), `self-test: a heap leak was not seen: ${grew}`);
  console.log("self-test: the deliberate leaks were caught");
}

const { values } = parseArgs({
  options: {
    calls: { type: "string", default: "1000000" },
    warmup: { type: "string", default: "10000" },
    group: { type: "string" },
    only: { type: "string" },
    check: { type: "boolean" },
  },
});
const calls = Number(values.calls);
const warmup = Math.min(Number(values.warmup), Math.floor(calls / 2));
assert.ok(Number.isInteger(calls) && calls > 1 && Number.isInteger(warmup) && warmup >= 0, "--calls is an integer of at least 2, and --warmup of at least 0");
assert.equal(typeof globalThis.gc, "function", "run with node --expose-gc");
const cases = buildCases();

if (values.check) {
  checkComplete(cases);
} else if (values.only) {
  const [good, bad] = cases[values.only];
  for (const thunk of good) assert.ok(!failed(thunk), `${values.only}: a call meant to succeed failed`);
  for (const thunk of bad) assert.ok(failed(thunk), `${values.only}: a call meant to fail succeeded`);
  const began = performance.now();
  const { grew, report } = await soak([...good, ...bad], calls, warmup);
  const verdict = grew.length ? `FAIL (${grew.join(", ")} grew)` : "ok";
  const seconds = ((performance.now() - began) / 1000).toFixed(1);
  console.log(`${values.only}: ${verdict}; ${calls} calls in ${seconds} s; ${report}`);
  process.exitCode = grew.length ? 1 : 0;
} else {
  assert.ok(!values.group || values.group === "core" || values.group in GROUPS, `no group ${values.group}`);
  checkComplete(cases);
  await selfTest();
  for (const name of Object.keys(cases)) {
    if (values.group && values.group !== groupOf(name)) continue;
    // A fresh process, so memory one operation freed cannot hide the next one's leak.
    const args = ["--expose-gc", fileURLToPath(import.meta.url), `--only=${name}`, `--calls=${calls}`, `--warmup=${warmup}`];
    if (spawnSync(process.execPath, args, { stdio: "inherit" }).status !== 0) process.exitCode = 1;
  }
}
