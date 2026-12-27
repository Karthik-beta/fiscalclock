# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The ``fiscalclock-mcp`` command: the MCP server over standard input and output.

It reads one message per line and writes one reply per line until standard
input closes. ``crates/mcp`` holds everything else.
"""

import os
import sys

from ._fiscalclock import MCP_MAX_MESSAGE_BYTES, mcp_reply


def main() -> None:
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    try:
        # One byte over the limit is enough for the server to reject the line,
        # so the rest of it is read and dropped.
        while line := stdin.readline(MCP_MAX_MESSAGE_BYTES + 1):
            rest = line
            while rest and not rest.endswith(b"\n"):
                rest = stdin.readline(MCP_MAX_MESSAGE_BYTES + 1)
            reply = mcp_reply(line.removesuffix(b"\n").decode("utf-8", "replace"))
            if reply is not None:
                stdout.write(reply.encode("utf-8") + b"\n")
                stdout.flush()
    except KeyboardInterrupt:
        pass
    except OSError:
        # The client closed its end. Python flushes standard output again on
        # exit, which must not fail: https://docs.python.org/3/library/signal.html#note-on-sigpipe
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
