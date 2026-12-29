// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// A load of fiscalclock that fails once, as with no network, is tried again. In
// its own file: node --test gives it a process in which fiscalclock is not loaded.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { test } from "node:test";

// The first copy of the entry point throws while it loads, as web.js does when
// its fetch of the WebAssembly module fails. JavaScript keeps that error for the
// module's URL, as a browser does.
registerHooks({
  load: (url, context, nextLoad) =>
    url.endsWith("/fiscalclock/dist/node.js")
      ? { format: "module", source: 'throw new Error("Failed to fetch");', shortCircuit: true }
      : nextLoad(url, context),
});
globalThis.CustomFunctions = { associate: () => {}, ErrorCode: {}, Error };
const { label } = await import("./functions.js");

test("the call after a failed load succeeds", async () => {
  const definition = readFileSync(new URL("../../docs/examples/retail-4-5-4.json", import.meta.url), "utf8");
  await assert.rejects(label("2024-02-04", "week", definition), /Failed to fetch/);
  assert.equal(await label("2024-02-04", "week", definition), "FY2024 W01");
});
