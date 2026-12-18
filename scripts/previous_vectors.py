# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Runs the previous release's conformance vectors against this core.

ADR-0040 (Gate E item 6): every case of the newest release tag's
``conformance/vectors/`` passes, except the cases that the current release (including its
earlier candidates) or Unreleased lists in CHANGELOG.md or changelog.d/,
each beside the issue that changed it. The test that checks
this is ``previous_release_vectors`` in ``crates/core/tests/conformance.rs``,
which is ignored unless this script has written ``target/previous-vectors/``.

The newest release is the highest ``vX.Y.Z`` tag (release candidates are
skipped), taken from the local tags or, in a clone without tags such as CI's,
from ``origin``. Standard library, git and cargo. Run with
``python -I scripts/previous_vectors.py``.
"""

import io
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "target" / "previous-vectors"
RELEASE = re.compile(r"v(\d+)\.(\d+)\.(\d+)")


def git(*args, **kwargs):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, **kwargs).stdout


def newest(tags):
    releases = [t for t in tags if RELEASE.fullmatch(t)]
    return max(releases, key=lambda t: tuple(map(int, RELEASE.fullmatch(t).groups())), default=None)


def main():
    tag = newest(git("tag", "--list", "v*", text=True).split())
    if tag is None:
        refs = git("ls-remote", "--tags", "--refs", "origin", "v*", text=True).split()
        tag = newest(r.removeprefix("refs/tags/") for r in refs if r.startswith("refs/tags/"))
        if tag is None:
            sys.exit("no release tag found locally or on origin")
        git("fetch", "--no-tags", "--depth=1", "origin", f"refs/tags/{tag}:refs/tags/{tag}")
    shutil.rmtree(OUT, ignore_errors=True)
    archive = git("archive", "--format=tar", tag, "conformance/vectors")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            member.name = member.name.removeprefix("conformance/vectors").lstrip("/")
        tar.extractall(OUT, members=[m for m in tar.getmembers() if m.name], filter="data")
    print(f"{tag}'s conformance/vectors written to {OUT.relative_to(ROOT).as_posix()}", flush=True)
    cargo = ["cargo", "test", "--release", "-p", "fiscalclock", "--locked", "--test", "conformance",
             "--", "--ignored", "--exact", "previous_release_vectors"]
    sys.exit(subprocess.run(cargo, cwd=ROOT).returncode)


if __name__ == "__main__":
    main()
