// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// The coding agents' guide is one Markdown file, so its code cannot import the
// tested examples. This holds every block equal to one, and its error table
// equal to the catalogue.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const repo = join(import.meta.dirname, "..", "..", "..");
const read = (path: string) => readFileSync(join(repo, path), "utf8").replace(/\r\n/g, "\n");
const guide = read("skills/fiscalclock/SKILL.md");

// scripts/test-examples.mjs runs these files; the definitions are what they open.
const tested = ["docs/examples", "website/examples/python", "website/examples/js"].flatMap((dir) =>
  readdirSync(join(repo, dir))
    .filter((file) => /\.(json|py|mjs|out)$/.test(file))
    .map((file) => read(`${dir}/${file}`).replace(/^(#|\/\/) SPDX-.*\n/gm, "").trim()),
);

test("every code block in the guide is a tested example file", () => {
  const blocks = [...guide.matchAll(/^```.*\n([\s\S]*?)^```$/gm)].map((match) => match[1]!.trim());
  assert.ok(blocks.length > 5);
  assert.deepEqual(blocks.filter((block) => !tested.includes(block)), []);
});

test("the guide's error table names each code of the catalogue once", () => {
  const codes = (text: string, pattern: RegExp) => [...text.matchAll(pattern)].map((match) => match[1]!).sort();
  const catalogue = codes(read("spec/api-v1.md").split("\n## Error catalogue\n")[1]!, /^\| `([A-Z_]+)` \|/gm);
  const rows = guide.split("\n## Act on errors by code\n")[1]!.split("\n## ")[0]!.match(/^\| `.*$/gm)!;
  const listed = codes(rows.map((row) => row.split("|")[1]).join(), /`([A-Z_]+)`/g);
  assert.deepEqual(listed, catalogue);
});
