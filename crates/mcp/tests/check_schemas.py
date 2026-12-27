# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Check that every tool result in the MCP transcript matches its tool's output schema.

Usage, after ``cargo test -p fiscalclock-mcp`` has written the transcript:
    uv run --no-project --with jsonschema==4.26.0 python -I crates/mcp/tests/check_schemas.py

It also checks that the schemas themselves are valid JSON Schema 2020-12, the
MCP default, that every tool has a successful call in session.jsonl, and that
the arguments of each successful call match the tool's input schema.
"""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[3]


def validator(schema):
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def lines(path):
    return [json.loads(line) for line in (ROOT / path).read_text(encoding="utf-8").splitlines()]


def main():
    entries = lines("crates/mcp/tests/session.jsonl")
    sent = [json.loads(entry["send"]) for entry in entries if "result" in (entry["expect"] or {})]
    params = {request["id"]: request.get("params") for request in sent}
    results = {reply["id"]: reply["result"] for reply in lines("target/transcripts/mcp-rust.txt") if "result" in reply}
    tools = {tool["name"]: tool for result in results.values() for tool in result.get("tools", [])}
    inputs = {name: validator(tool["inputSchema"]) for name, tool in tools.items()}
    outputs = {name: validator(tool["outputSchema"]) for name, tool in tools.items()}
    checked = dict.fromkeys(tools, 0)
    problems = []
    for id_, result in results.items():
        if "structuredContent" not in result:
            continue
        name = params[id_]["name"]
        for what, check, value in (("arguments", inputs[name], params[id_]["arguments"]),
                                   ("result", outputs[name], result["structuredContent"])):
            problems += [f"{id_} {name} {what}: {error.json_path}: {error.message}" for error in check.iter_errors(value)]
        checked[name] += 1
    problems += [f"{name}: no successful call in session.jsonl" for name, count in checked.items() if not count]
    print(", ".join(f"{name}: {count} results" for name, count in checked.items()))
    if problems or not tools:
        sys.exit("\n".join(problems) or "no tools in the transcript")


if __name__ == "__main__":
    main()
