// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { serve } from "../scripts/serve-with-headers.mjs";

// scripts/check_definition_schema.py checks every conformance vector against
// spec/definition-v1.schema.json, so the published file must be that file.
const PATH = "/schema/definition-v1.schema.json";
const spec = join(import.meta.dirname, "..", "..", "spec", "definition-v1.schema.json");

test("the published definition schema is the spec's file, byte for byte, at its $id", async ({ request }) => {
  // Playwright's own server ignores vercel.json, which sets these headers.
  const server = serve();
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const response = await request.get(`http://127.0.0.1:${(server.address() as AddressInfo).port}${PATH}`);
  const body = await response.body();
  server.close();
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toBe("application/schema+json; charset=utf-8");
  expect(response.headers()["access-control-allow-origin"]).toBe("*");
  expect(body.equals(readFileSync(spec))).toBe(true);
  expect(JSON.parse(body.toString("utf8")).$id).toBe(`https://fiscalclock.karthik.nz${PATH}`);
});
