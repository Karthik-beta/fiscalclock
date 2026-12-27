# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Write each conformance vector's definition to corpus/<target>/ as a seed.

Usage, from the repository root: python -I fuzz/seed_corpus.py
validate_json and mcp read the files as JSON text. The other targets read their
input as choices, so any bytes seed them; the same files give them a start.
mcp also gets the messages of the MCP test session.
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent
VECTORS = ROOT.parent / "conformance" / "vectors"

for target in ("validate_json", "validate_structured", "parse_label", "parent_dimension", "cli_args", "describe", "infer", "mcp", "arrow"):
    out = ROOT / "corpus" / target
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(VECTORS.rglob("*.json")):
        definition = json.loads(path.read_text(encoding="utf-8")).get("definition")
        if isinstance(definition, dict):
            text = json.dumps(definition, ensure_ascii=False, separators=(",", ":"))
            (out / f"{path.parent.name}-{path.stem}.json").write_text(text, encoding="utf-8")
            count += 1
    if target == "mcp":
        for number, line in enumerate((ROOT.parent / "crates/mcp/tests/session.jsonl").read_text(encoding="utf-8").splitlines()):
            (out / f"session-{number}.json").write_text(json.loads(line)["send"], encoding="utf-8")
            count += 1
    print(f"{target}: {count} seeds")
