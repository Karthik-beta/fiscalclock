// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
// Type-checks typecheck/usage.ts against the built package as a consumer
// would (ADR-0030, rule 6): the package's manifest and dist/ are copied into
// node_modules/fiscalclock of a temporary project, which is checked in strict
// mode under each module resolution. Run after `npm run build`.
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL("..", import.meta.url));
const resolutions = [
  // [name, module, moduleResolution, TypeScript package]
  ["nodenext", "nodenext", "nodenext", "typescript"],
  ["bundler", "esnext", "bundler", "typescript"],
  // TypeScript 7 removed node10 (error TS5108), so TypeScript 5 checks it.
  ["node10", "commonjs", "node10", "typescript-5"],
];

const dir = mkdtempSync(join(tmpdir(), "fiscalclock-typecheck-"));
let failed = false;
try {
  const pkg = join(dir, "node_modules", "fiscalclock");
  cpSync(join(here, "package.json"), join(pkg, "package.json"));
  cpSync(join(here, "dist"), join(pkg, "dist"), { recursive: true });
  cpSync(join(here, "typecheck", "usage.ts"), join(dir, "usage.ts"));
  writeFileSync(join(dir, "package.json"), JSON.stringify({ type: "module", private: true }));
  for (const [name, module, moduleResolution, ts] of resolutions) {
    const compilerOptions = { module, moduleResolution, target: "es2022", strict: true, noEmit: true, types: [], lib: ["es2022", "dom"] };
    writeFileSync(join(dir, `tsconfig.${name}.json`), JSON.stringify({ compilerOptions, files: ["usage.ts"] }));
    const tsc = join(here, "node_modules", ts, "bin", "tsc");
    try {
      execFileSync(process.execPath, [tsc, "-p", `tsconfig.${name}.json`], { cwd: dir, stdio: "inherit" });
      console.log(`ok: ${name}`);
    } catch {
      console.error(`FAIL: ${name}`);
      failed = true;
    }
  }
} finally {
  rmSync(dir, { recursive: true, force: true });
}
process.exitCode = failed ? 1 : 0;
