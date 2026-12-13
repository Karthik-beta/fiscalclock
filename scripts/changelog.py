# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Changelog fragments: each pull request adds a file to changelog.d/ instead
of editing CHANGELOG.md, so two pull requests never conflict over it.

A fragment is named ``<slug>.<section>.md``, where the section is one of
added, changed, deprecated, removed, fixed or security, and holds one or more
Markdown list items. changelog.d/README.md gives an example.

Usage:
  python -I scripts/changelog.py check            # check every fragment
  python -I scripts/changelog.py preview          # print the next release's section
  python -I scripts/changelog.py release 0.4.0 2026-12-20

``release`` moves the entries under "Unreleased" in CHANGELOG.md and every
fragment into a new ``## [x.y.z] - YYYY-MM-DD`` section, updates the links at
the bottom, and deletes the fragments. Standard library only.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAGMENTS = ROOT / "changelog.d"
CHANGELOG = ROOT / "CHANGELOG.md"
# The section order of Keep a Changelog 1.1.0, https://keepachangelog.com/en/1.1.0/
SECTIONS = ("added", "changed", "deprecated", "removed", "fixed", "security")
NAME = re.compile(rf"^[a-z0-9][a-z0-9-]*\.({'|'.join(SECTIONS)})\.md$")
REPO = "https://github.com/Karthik-beta/fiscalclock"


def fragments(folder=FRAGMENTS):
    """(path, section, text) for each fragment, sorted by file name; exits on a bad one."""
    found, problems = [], []
    for path in sorted(folder.glob("*")):
        if path.name == "README.md":
            continue
        match = NAME.match(path.name)
        text = path.read_text(encoding="utf-8").strip() if path.is_file() else ""
        if not match:
            problems.append(f"{path.name}: name it <slug>.<section>.md, the section one of {', '.join(SECTIONS)}")
        elif not text.startswith("- "):
            problems.append(f"{path.name}: write one or more Markdown list items, each starting with '- '")
        elif re.search(r"\]\((?!https://)", text):
            # The text moves from changelog.d/ to the repository root at release.
            problems.append(f"{path.name}: write every link as a full https:// URL; a relative link breaks when the entry moves into CHANGELOG.md")
        else:
            found.append((path, match[1], text))
    if problems:
        sys.exit("\n".join(problems))
    return found


def compile_release(changelog, entries, version, day):
    """CHANGELOG.md text with "Unreleased" and ``entries`` moved to ``version``."""
    head, sep, rest = changelog.partition("## [Unreleased]\n")
    if not sep:
        sys.exit("CHANGELOG.md has no '## [Unreleased]' heading")
    nxt = re.search(r"^## \[", rest, re.M)
    unreleased, older = (rest[: nxt.start()], rest[nxt.start():]) if nxt else (rest, "")
    by_section = {s: [] for s in SECTIONS}
    for title, body in re.findall(r"^### (\w+)\n(.*?)(?=^### |\Z)", unreleased, re.M | re.S):
        if title.lower() not in by_section:
            sys.exit(f"CHANGELOG.md: unknown section '### {title}' under Unreleased")
        if body.strip():
            by_section[title.lower()].append(body.strip())
    for section, text in entries:
        by_section[section].append(text)
    parts = [f"### {s.title()}\n\n" + "\n".join(by_section[s]) + "\n" for s in SECTIONS if by_section[s]]
    if not parts:
        sys.exit("nothing to release: no entries under Unreleased and no fragments")
    released = f"## [Unreleased]\n\n## [{version}] - {day}\n\n" + "\n".join(parts) + "\n"
    text = head + released + older
    link = re.search(rf"^\[Unreleased\]: {re.escape(REPO)}/compare/(v\d+\.\d+\.\d+(?:-rc\.\d+)?)\.\.\.HEAD$", text, re.M)
    if not link:
        sys.exit("CHANGELOG.md: no '[Unreleased]: .../compare/vX.Y.Z...HEAD' link")
    previous = link[1]
    return text.replace(
        link[0],
        f"[Unreleased]: {REPO}/compare/v{version}...HEAD\n[{version}]: {REPO}/compare/{previous}...v{version}",
    )


def self_test():
    sample = (
        "# Changelog\n\n## [Unreleased]\n\n### Changed\n\n- old change.\n\n"
        "## [0.1.0] - 2026-01-01\n\n### Added\n\n- first.\n\n"
        f"[Unreleased]: {REPO}/compare/v0.1.0...HEAD\n[0.1.0]: {REPO}/releases/tag/v0.1.0\n"
    )
    out = compile_release(sample, [("added", "- new thing."), ("changed", "- second change.")], "0.2.0", "2026-02-01")
    assert "## [Unreleased]\n\n## [0.2.0] - 2026-02-01\n\n### Added\n\n- new thing.\n\n" in out, out
    assert "### Changed\n\n- old change.\n- second change.\n\n## [0.1.0]" in out, out
    assert f"[Unreleased]: {REPO}/compare/v0.2.0...HEAD\n[0.2.0]: {REPO}/compare/v0.1.0...v0.2.0\n" in out, out
    # A release candidate's tag has a fourth dot, and the final release follows it.
    out = compile_release(out.replace("v0.2.0...HEAD", "v0.3.0-rc.1...HEAD"), [("fixed", "- a fix.")], "0.3.0", "2026-03-01")
    assert f"[Unreleased]: {REPO}/compare/v0.3.0...HEAD\n[0.3.0]: {REPO}/compare/v0.3.0-rc.1...v0.3.0\n" in out, out


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "check" and len(sys.argv) == 2:
        self_test()
        found = fragments()
        if found:
            compile_release(CHANGELOG.read_text(encoding="utf-8"), [(s, t) for _, s, t in found], "0.0.0", "2000-01-01")
        print(f"{len(found)} changelog fragments: ok")
    elif command == "preview" and len(sys.argv) == 2:
        found = fragments()
        text = compile_release(CHANGELOG.read_text(encoding="utf-8"), [(s, t) for _, s, t in found], "next", "YYYY-MM-DD")
        sys.stdout.reconfigure(newline="\n")
        print(re.search(r"^## \[next\].*?(?=^## \[)", text, re.M | re.S)[0].strip())
    elif command == "release" and len(sys.argv) == 4:
        version, day = sys.argv[2].removeprefix("v"), sys.argv[3]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            sys.exit("the date must be YYYY-MM-DD")
        found = fragments()
        text = compile_release(CHANGELOG.read_text(encoding="utf-8"), [(s, t) for _, s, t in found], version, day)
        CHANGELOG.write_text(text, encoding="utf-8", newline="\n")
        for path, _, _ in found:
            path.unlink()
        print(f"CHANGELOG.md: {version} from {len(found)} fragments and the Unreleased entries")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
