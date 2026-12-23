# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Replays the MCP session through the installed ``fiscalclock-mcp`` command.

``crates/mcp/tests/session.rs`` checks the replies. This writes them to
``target/transcripts/mcp-python.txt``, and CI requires that file to be identical
to the Rust one byte for byte.
"""

import json
import shutil
import subprocess
import sysconfig
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SESSION = ROOT / "crates" / "mcp" / "tests" / "session.jsonl"
TRANSCRIPT = ROOT / "target" / "transcripts" / "mcp-python.txt"
COMMAND = shutil.which("fiscalclock-mcp", path=sysconfig.get_path("scripts"))


class McpSession(unittest.TestCase):
    def test_the_command_answers_every_message_and_exits_at_end_of_file(self):
        self.assertIsNotNone(COMMAND, "fiscalclock-mcp is not installed")
        entries = [json.loads(line) for line in SESSION.read_text(encoding="utf-8").splitlines()]
        messages = [entry["send"] for entry in entries]
        # Then a line over the size limit, and a last message without a newline.
        messages += ["é" * (1 << 20), '{"jsonrpc":"2.0","id":"last","method":"ping"}']
        ran = subprocess.run([COMMAND], input="\n".join(messages).encode(), capture_output=True, timeout=60)
        self.assertEqual((ran.returncode, ran.stderr), (0, b""))
        answered = sum(entry["expect"] is not None for entry in entries) + 2
        self.assertEqual(ran.stdout.count(b"\n"), answered)
        TRANSCRIPT.parent.mkdir(parents=True, exist_ok=True)
        TRANSCRIPT.write_bytes(ran.stdout)


if __name__ == "__main__":
    unittest.main()
