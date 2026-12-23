// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Builds the WebAssembly module and the TypeScript layer into dist/.
import { execFileSync } from "node:child_process";
import { rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL("..", import.meta.url));
const run = (cmd, args) => execFileSync(cmd, args, { cwd: here, stdio: "inherit", shell: process.platform === "win32" });

rmSync(new URL("../dist", import.meta.url), { recursive: true, force: true });
// Browsers download the .wasm file, so it is optimised as a whole, which drops unused code.
const lto = ["--config", "profile.release.lto=true", "--config", "profile.release.codegen-units=1"];
run("cargo", ["build", "-p", "fiscalclock-wasm", "--target", "wasm32-unknown-unknown", "--release", ...lto]);
run("wasm-bindgen", [
  "../../target/wasm32-unknown-unknown/release/fiscalclock_wasm.wasm",
  "--target", "web",
  "--out-dir", "dist/wasm",
]);
run("npx", ["tsc", "-p", "tsconfig.json"]);
