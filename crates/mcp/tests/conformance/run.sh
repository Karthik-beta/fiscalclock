#!/usr/bin/env bash
# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
# Runs the scenarios of the official MCP conformance tool that a tools-only
# server can meet, through http_bridge.py. The other server scenarios call
# tools, prompts and resources that only the tool's own example server has.
#
# Usage: run.sh CONFORMANCE_CHECKOUT SERVER_COMMAND
set -euo pipefail
here=$(dirname "$0")
port=8931

python -I "$here/http_bridge.py" "$port" "$2" &
bridge=$!
trap 'kill "$bridge"' EXIT
curl --silent --output /dev/null --retry 10 --retry-connrefused "http://127.0.0.1:$port/"

check() {
  node "$1/dist/index.js" server --url "http://127.0.0.1:$port/mcp" \
    --expected-failures "$here/expected-failures.yml" --spec-version "$2" --scenario "$3"
}
for scenario in server-stateless tools-list caching; do
  check "$1" 2026-07-28 "$scenario"
done
for scenario in server-initialize ping tools-list; do
  check "$1" 2025-11-25 "$scenario"
done
