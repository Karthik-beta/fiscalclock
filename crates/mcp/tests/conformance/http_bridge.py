# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Serve a stdio MCP server over HTTP, for the official conformance tool only.

The tool (https://github.com/modelcontextprotocol/conformance) can test a server
only through a URL. This passes each POST body to one child process as a line
and returns the reply line as JSON, so the tool checks the messages of the stdio
server. The status codes, which the specification sets for the HTTP transport,
are this bridge's own: they say nothing about the stdio server.

Usage: python -I http_bridge.py PORT COMMAND [ARGUMENT ...]
"""

import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

# Statuses for errors in https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http
STATUS = {-32601: 404, -32602: 400, -32600: 400, -32700: 400, -32022: 400}


class Bridge(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # One line per message: json.dumps writes no newline.
        server.stdin.write(json.dumps(body).encode() + b"\n")
        server.stdin.flush()
        if "id" not in body:
            self.answer(202, b"")
            return
        reply = server.stdout.readline()
        error = json.loads(reply).get("error")
        modern = "io.modelcontextprotocol/protocolVersion" in str(body) or body["method"] == "server/discover"
        self.answer(STATUS[error["code"]] if error and modern else 200, reply)

    def do_GET(self):
        self.answer(405, b"")

    do_DELETE = do_GET

    def answer(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    server = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    HTTPServer(("127.0.0.1", int(sys.argv[1])), Bridge).serve_forever()
