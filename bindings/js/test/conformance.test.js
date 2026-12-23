// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Replays the shared conformance stream through the npm package and writes the
// raw output of every case to target/transcripts/js.txt. The Rust and Python
// runners write the same transcript, and CI requires the three files to be
// identical byte for byte.

import assert from "node:assert/strict";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { callJson, inferJson, validateJson } from "../dist/node.js";

const root = new URL("../../../", import.meta.url);
const cases = new URL("conformance/cases.jsonl", root);
const transcriptDir = new URL("target/transcripts/", root);

function kind(v) {
  return v === null ? "null" : Array.isArray(v) ? "array" : typeof v;
}

function same(a, b) {
  if (kind(a) !== kind(b)) return false;
  if (kind(a) === "array") return a.length === b.length && a.every((x, i) => same(x, b[i]));
  if (kind(a) === "object") {
    const ka = Object.keys(a).sort();
    const kb = Object.keys(b).sort();
    return same(ka, kb) && ka.every((k) => same(a[k], b[k]));
  }
  return a === b;
}

function subset(want, got) {
  if (kind(want) === "object" && kind(got) === "object") return Object.entries(want).every(([k, v]) => k in got && subset(v, got[k]));
  return same(want, got);
}

function errorMatches(want, got) {
  return same(want.code, got.code) && same(want.path, got.path) && (!("details" in want) || same(want.details, got.details));
}

function runCase(c) {
  if (c.op === "validate") return validateJson(c.definition);
  if (c.op === "infer") return inferJson(c.args);
  return callJson(c.definition, c.op, c.args);
}

function checkCase(out, c) {
  const got = JSON.parse(out);
  if ("expect" in c) return same(c.expect, got);
  if ("expect_subset" in c) return subset(c.expect_subset, got);
  const errors = kind(got) === "object" && Array.isArray(got.errors) ? got.errors : [];
  const want = c.expect_error;
  if (Array.isArray(want)) return want.length === errors.length && want.every((w, i) => errorMatches(w, errors[i]));
  return errors.length > 0 && errorMatches(want, errors[0]);
}

test("every conformance case passes", () => {
  const records = readFileSync(cases, "utf8").split("\n");
  if (records.at(-1) === "") records.pop();
  assert.ok(records.length > 0, `no cases in ${fileURLToPath(cases)}`);
  const lines = [];
  const failures = [];
  for (const record of records) {
    const c = JSON.parse(record);
    const out = runCase(c);
    lines.push(`${c.id}\t${out}\n`);
    if (!checkCase(out, c)) failures.push(`${c.id}: ${c.op} ${c.args} -> ${out.slice(0, 600)}`);
  }
  mkdirSync(transcriptDir, { recursive: true });
  writeFileSync(new URL("js.txt", transcriptDir), lines.join(""));
  assert.deepEqual(failures, []);
});
