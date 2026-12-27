// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Replays the MCP session through the fiscalclock-mcp command.
// crates/mcp/tests/session.rs checks the replies. This writes them to
// target/transcripts/mcp-js.txt, and CI requires that file to be identical to
// the Rust one byte for byte.

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const root = new URL("../../../", import.meta.url);
const command = fileURLToPath(new URL("../dist/mcp.js", import.meta.url));

test("the MCP command answers every message and exits at end of file", () => {
  const session = readFileSync(new URL("crates/mcp/tests/session.jsonl", root), "utf8");
  const entries = session.trimEnd().split("\n").map((line) => JSON.parse(line));
  const messages = entries.map((entry) => entry.send);
  // Then a line over the size limit, and a last message without a newline.
  messages.push("é".repeat(1 << 20), '{"jsonrpc":"2.0","id":"last","method":"ping"}');
  const ran = spawnSync(process.execPath, [command], { input: messages.join("\n"), timeout: 60_000, maxBuffer: 1 << 26 });
  assert.deepEqual([ran.status, ran.stderr.toString()], [0, ""]);
  const answered = entries.filter((entry) => entry.expect !== null).length + 2;
  assert.equal(ran.stdout.toString().split("\n").length - 1, answered);
  const transcripts = new URL("target/transcripts/", root);
  mkdirSync(transcripts, { recursive: true });
  writeFileSync(new URL("mcp-js.txt", transcripts), ran.stdout);
});
