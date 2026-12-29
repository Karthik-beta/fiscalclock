// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// What Excel on the web needs from the page and its server before it calls a function.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("a page of another site can read functions.json", async (t) => {
  const server = spawn(process.execPath, ["serve.mjs", "--http"], { cwd: import.meta.dirname });
  t.after(() => server.kill());
  await once(server.stdout, "data");
  const response = await fetch("http://localhost:3000/functions.json");
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("access-control-allow-origin"), "*");
});

test("the page tells Office that it is ready", () => {
  assert.match(readFileSync(new URL("index.html", import.meta.url), "utf8"), /Office\.onReady\(/);
});
