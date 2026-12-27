// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Runs functions.js in Node: Microsoft's Office-Addin-Mock stands in for the
// workbook, and a few lines stand in for the custom-functions host.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { OfficeMockObject } from "office-addin-mock";

const registered = {};
globalThis.CustomFunctions = {
  associate: (id, fn) => (registered[id] = fn),
  ErrorCode: { invalidValue: "#VALUE!" },
  Error: class extends Error {
    constructor(code, message) {
      super(message);
      this.code = code;
    }
  },
};

/** An Excel whose DATE(2000,1,1) is `serial`. The mock fails a value read without load and sync. */
function excel(serial) {
  return {
    run: (callback) =>
      callback(
        new OfficeMockObject({
          workbook: {
            functions: {
              result: { value: serial },
              date() {
                return this.result;
              },
            },
          },
        }),
      ),
  };
}

const definition = readFileSync(new URL("../../docs/examples/retail-4-5-4.json", import.meta.url), "utf8");
globalThis.Excel = excel(36526);
const { label, toIsoDate } = await import("./functions.js");

const rejects = (promise, code) => assert.rejects(promise, (error) => error.message.includes(code));

test("the ids in functions.json are the ids registered", () => {
  const { functions } = JSON.parse(readFileSync(new URL("functions.json", import.meta.url), "utf8"));
  assert.deepEqual(functions.map((f) => f.id), Object.keys(registered));
});

test("serial dates in both date systems", () => {
  // 1900 system: 1 is 1900-01-01, and serial 60 does not exist.
  assert.equal(toIsoDate(1, false), "1900-01-01");
  assert.equal(toIsoDate(59, false), "1900-02-28");
  assert.equal(toIsoDate(61, false), "1900-03-01");
  assert.equal(toIsoDate(36526, false), "2000-01-01");
  assert.equal(toIsoDate(2958465, false), "9999-12-31");
  assert.equal(toIsoDate(35064, true), "2000-01-01");
  assert.equal(toIsoDate(2957003, true), "9999-12-31");
  for (const [value, system] of [[60, false], [0, false], [0, true], [-1, false], [2958466, false], [2957004, true], [1e20, false], [true, false], [null, false]]) {
    assert.throws(() => toIsoDate(value, system), /INVALID_DATE/, `${value}`);
  }
  assert.throws(() => toIsoDate(45326.5, false), /TIMESTAMP_REJECTED/);
});

test("labels from a definition the caller passes", async () => {
  // 45326 is 2024-02-04, the first day of fiscal 2024 in docs/cli.md.
  assert.equal(await label(45326, "week", definition), "FY2024 W01");
  assert.equal(await label(45325, "Week", definition), "FY2023 W53");
  assert.equal(await label("2024-02-03", "quarter", definition), "FY2023 Q4");
});

test("errors reach the cell with their fiscalclock code", async () => {
  await rejects(label(45326.25, "week", definition), "TIMESTAMP_REJECTED");
  await rejects(label("2024-02-03T00:00", "week", definition), "INVALID_DATE");
  await rejects(label("2024-02-03", "month", definition), "INVALID_ARGUMENT");
  await rejects(label("2024-02-03", "week", "{}"), "MISSING_FIELD");
});

test("a 1904 workbook", async () => {
  // A second copy of the module, because the date system is read once.
  const fresh = await import("./functions.js?1904");
  globalThis.Excel = excel(35064);
  assert.equal(await fresh.label(45326 - 1462, "week", definition), "FY2024 W01");
});
