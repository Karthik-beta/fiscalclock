# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Keeps the OpenSSF Scorecard and Best Practices results from going down.

Without arguments (every pull request, offline): checks the repository files
that Scorecard reads for the checks the repository controls (Pinned-Dependencies,
Token-Permissions, Binary-Artifacts, and the files behind Security-Policy,
License, Dependency-Update-Tool, SAST, Fuzzing, CI-Tests and the release
checks). zizmor covers Dangerous-Workflow.

``--online`` (weekly): compares the published Scorecard result and the Best
Practices project record with the baseline in .github/scores.json, and fails if
any score is lower. ``--online --raise`` writes the higher values into the
baseline, never lower ones.

Standard library only. Run with ``python -I scripts/check_scores.py``.
"""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / ".github" / "scores.json"
SCORECARD = "https://api.scorecard.dev/projects/github.com/Karthik-beta/fiscalclock"
BEST_PRACTICES = "https://www.bestpractices.dev/projects/17766.json"
LEVELS = ["in_progress", "passing", "silver", "gold"]

REQUIRED = {
    "SECURITY.md": "Security-Policy",
    "LICENSE-MIT": "License",
    "LICENSE-APACHE": "License",
    ".github/dependabot.yml": "Dependency-Update-Tool",
    ".github/workflows/codeql.yml": "SAST",
    ".github/workflows/fuzz.yml": "Fuzzing",
    ".github/workflows/ci.yml": "CI-Tests",
    ".github/workflows/scorecard.yml": "the Scorecard result itself",
    ".github/workflows/release.yml": "Signed-Releases and Packaging",
}
# Headings that the Best Practices answers link to (bestpractices.dev project 17766).
CITED = {
    "GOVERNANCE.md": ["## Continuity", "## Maintainers"],
    "CONTRIBUTING.md": ["## Code review", "## Dependencies"],
    "SECURITY.md": ["## Reporting a vulnerability", "## Supported versions", "## Handling security findings",
                    "## Secrets and credentials"],
    "ASSURANCE.md": ["## Security review, 9 Dec 2026"],
    "RELEASING.md": ["## Reproducing a release"],
}
BINARY = re.compile(r"\.(exe|dll|so|dylib|a|o|obj|lib|jar|class|war|pyc|pyo|whl|egg|wasm|deb|rpm|msi|apk|bin|elf)$", re.I)
USES = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)")
# Local references, as Scorecard reads them: "./" or GitHub's self-repository "$/".
PINNED_USES = re.compile(r"^(\./|\$/|docker://\S+@sha256:[0-9a-f]{64}$|[^@\s]+@[0-9a-f]{40}$)")
PIP = re.compile(r"\bpip3?\s+install\b")
PIP_PINNED = re.compile(r"--require-hashes|--no-index|(?:^|\s)\S+\.whl\b")
UNPINNED = [
    (re.compile(r"\bnpm\s+(install|i|add)\b"), "npm install resolves versions at install time: use npm ci"),
    (re.compile(r"\b(curl|wget)\b[^|#]*\|\s*(sudo\s+)?(ba|z)?sh\b"), "piping a download into a shell"),
    (re.compile(r"\bgo\s+install\s+\S+@latest\b"), "go install @latest"),
    (re.compile(r"^\s*FROM\s+(?!\S+@sha256:)\S+", re.I), "container image not pinned by digest"),
]


def tracked(*patterns):
    out = subprocess.run(["git", "ls-files", "-z", *patterns], cwd=ROOT, capture_output=True, check=True).stdout
    return [n for n in out.decode().split("\0") if n]


def check_workflow(text):
    """Problems in one workflow file, as (line number, message)."""
    problems = []
    if not re.search(r"^permissions:\s*(\{\}|read-all)?\s*$", text, re.M):
        problems.append((1, "no top-level permissions block: add `permissions: {}` or `contents: read` (Token-Permissions)"))
    top = re.search(r"^permissions:\s*\n((?:[ \t]+.*\n)+)", text, re.M)
    if top and any(not re.match(r"\s*(contents|actions|metadata):\s*read\s*(#.*)?$", line)
                   for line in top.group(1).splitlines() if line.strip()):
        problems.append((1, "top-level permissions grant write access: grant it per job (Token-Permissions)"))
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split(" #", 1)[0]
        if code.lstrip().startswith("#"):
            continue
        m = USES.match(code)
        if m and not PINNED_USES.match(m.group(1)):
            problems.append((n, f"{m.group(1)} is not pinned to a full commit SHA (Pinned-Dependencies)"))
        if PIP.search(code) and not PIP_PINNED.search(code):
            problems.append((n, "pip install without --require-hashes or local wheels (Pinned-Dependencies)"))
        for pattern, why in UNPINNED:
            if pattern.search(code):
                problems.append((n, f"{why} (Pinned-Dependencies)"))
    return problems


def offline():
    problems = []
    for name in tracked(".github/workflows/*.yml", ".github/workflows/*.yaml", "**/action.yml", "action.yml"):
        problems += [(name, n, msg) for n, msg in check_workflow((ROOT / name).read_text(encoding="utf-8"))]
    for name in tracked("*.sh", "**/Dockerfile", "Dockerfile"):
        for n, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
            for pattern, why in UNPINNED:
                if pattern.search(line):
                    problems.append((name, n, f"{why} (Pinned-Dependencies)"))
    problems += [(name, 1, "binary file in the repository (Binary-Artifacts)") for name in tracked() if BINARY.search(name)]
    problems += [(name, 0, f"missing: Scorecard reads it for {why}") for name, why in REQUIRED.items() if not (ROOT / name).is_file()]
    for name, headings in CITED.items():
        lines = (ROOT / name).read_text(encoding="utf-8").splitlines() if (ROOT / name).is_file() else []
        problems += [(name, 0, f"heading {h!r} is gone: a Best Practices answer links to it") for h in headings if h not in lines]
    if not tracked("fuzz/fuzz_targets/*.rs"):
        problems.append(("fuzz/fuzz_targets", 0, "no fuzz targets (Fuzzing)"))
    for name, n, msg in problems:
        print(f"{name}:{n}: {msg}")
    return 1 if problems else 0


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "fiscalclock-check-scores"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def current():
    card = fetch(SCORECARD)
    badge = fetch(BEST_PRACTICES)
    scores = {f"scorecard:{c['name']}": c["score"] for c in card["checks"] if c["score"] >= 0}
    scores["scorecard:total"] = card["score"]
    scores["best_practices:level"] = LEVELS.index(badge["badge_level"])
    for i, level in enumerate(["passing", "silver", "gold"]):
        scores[f"best_practices:{level}_percent"] = badge[f"badge_percentage_{i}"]
    for i in (1, 2, 3):
        scores[f"best_practices:baseline_{i}_percent"] = badge[f"badge_percentage_baseline_{i}"]
    return scores


def compare(baseline, now):
    """Names whose score is lower now than in the baseline, or missing."""
    return [f"{k}: {v} in the baseline, {now.get(k, 'missing')} now" for k, v in sorted(baseline.items())
            if now.get(k, -1) < v]


def online(raise_baseline):
    baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
    now = current()
    drops = compare(baseline, now)
    for line in drops:
        print(f"lower: {line}")
    if raise_baseline:
        merged = {k: max(baseline.get(k, v), v) for k, v in now.items()}
        BASELINE.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {BASELINE.relative_to(ROOT)}")
    return 1 if drops else 0


def self_test():
    good = "permissions: {}\njobs:\n  a:\n    steps:\n      - uses: actions/checkout@" + "a" * 40 + " # v7\n"
    assert check_workflow(good) == [], check_workflow(good)
    assert check_workflow("permissions:\n  contents: read\n") == []
    assert len(check_workflow("on: push\n")) == 1
    assert len(check_workflow("permissions:\n  contents: write\n")) == 1
    assert len(check_workflow("permissions: {}\n      - uses: actions/checkout@v4\n")) == 1
    assert check_workflow("permissions: {}\n    uses: $/.github/workflows/build.yml\n") == []
    assert len(check_workflow("permissions: {}\n        run: pip install maturin\n")) == 1
    assert check_workflow("permissions: {}\n        run: pip install --require-hashes -r r.txt\n") == []
    assert check_workflow("permissions: {}\n        run: python -m pip install picked/*.whl\n") == []
    assert len(check_workflow("permissions: {}\n        run: npm install\n")) == 1
    assert check_workflow("permissions: {}\n        run: npm ci\n") == []
    assert len(check_workflow("permissions: {}\n        run: curl -sSf https://x | sh\n")) == 1
    assert compare({"a": 9, "b": 1}, {"a": 8, "b": 2}) == ["a: 9 in the baseline, 8 now"]
    assert compare({"a": 1}, {}) == ["a: 1 in the baseline, missing now"]


if __name__ == "__main__":
    self_test()
    args = sys.argv[1:]
    sys.exit(online("--raise" in args) if "--online" in args else offline())
