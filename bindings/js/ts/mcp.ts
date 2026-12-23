#!/usr/bin/env node
// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// The fiscalclock-mcp command: the MCP server over standard input and output.
// It reads one message per line and writes one reply per line until standard
// input closes. crates/mcp holds everything else.
import { once } from "node:events";
import "./node.js";
import { mcpMaxMessageBytes, mcpReply } from "../dist/wasm/fiscalclock_wasm.js";

async function main(): Promise<void> {
  const limit = mcpMaxMessageBytes();
  let line: Buffer[] = [];
  let size = 0;

  // One byte over the limit is enough for the server to reject the line, so
  // the rest of it is dropped.
  const store = (bytes: Buffer): void => {
    const kept = bytes.subarray(0, limit + 1 - size);
    line.push(kept);
    size += kept.length;
  };
  const answer = async (): Promise<void> => {
    const reply = mcpReply(Buffer.concat(line).toString("utf8"));
    line = [];
    size = 0;
    if (reply !== undefined && !process.stdout.write(`${reply}\n`)) await once(process.stdout, "drain");
  };

  // The client closed its end.
  process.stdout.on("error", () => process.exit());
  for await (const chunk of process.stdin as AsyncIterable<Buffer>) {
    let start = 0;
    for (let end = chunk.indexOf(10); end !== -1; end = chunk.indexOf(10, start)) {
      store(chunk.subarray(start, end));
      await answer();
      start = end + 1;
    }
    store(chunk.subarray(start));
  }
  if (size > 0) await answer();
}

await main();
