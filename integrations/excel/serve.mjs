// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Serves this folder at https://localhost:3000 for a manual test, with the
// certificate that `npx office-addin-dev-certs install` makes. `--http` serves
// without TLS, to look at the page in a browser outside Excel.
import { readFileSync } from "node:fs";
import { readFile } from "node:fs/promises";
import http from "node:http";
import https from "node:https";
import { homedir } from "node:os";
import { extname, join, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL(".", import.meta.url));
const icon = join(root, "../../assets/brand/icons/icon-192.png");
const types = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".json": "application/json",
  ".wasm": "application/wasm",
  ".png": "image/png",
  ".xml": "text/xml",
};

async function handle(request, response) {
  try {
    const path = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    const file = path === "/icon.png" ? icon : join(root, path);
    if (path !== "/icon.png" && !file.startsWith(root.endsWith(sep) ? root : root + sep)) throw new Error("outside");
    const body = await readFile(file);
    response.writeHead(200, {
      "Content-Type": types[extname(file)] ?? "application/octet-stream",
      "Cache-Control": "no-store",
      // Excel on the web reads functions.json from its own origin; without this it registers no function.
      "Access-Control-Allow-Origin": "*",
    });
    response.end(body);
  } catch {
    response.writeHead(404).end();
  }
}

const plain = process.argv.includes("--http");
let server;
if (plain) {
  server = http.createServer(handle);
} else {
  const certs = join(homedir(), ".office-addin-dev-certs");
  server = https.createServer({ cert: readFileSync(join(certs, "localhost.crt")), key: readFileSync(join(certs, "localhost.key")) }, handle);
}
server.listen(3000, "localhost", () => console.log(`${plain ? "http" : "https"}://localhost:3000/index.html`));
