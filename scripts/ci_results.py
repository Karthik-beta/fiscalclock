# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Plans a ci.yml run, judges it, and remembers which jobs passed on which inputs.

- ``plan`` (the changes job) prints ci.yml's outputs: the jobs that the change
  needs, those of them whose result is reused, those that run, and their legs.
- ``verdict`` (the ci-passed job) fails unless every needed job passed or was
  reused, and writes the results file.

**Legs.** A pull request and a push to main run the legs of LEGS without
``full``. The nightly run and a manual run are full runs: every job, every leg.

**Reuse.** Only a pull request from a branch of this repository reuses a result,
and only when everything that can change it is the same: the files that
changed_jobs.py says the job reads, the job's definition, its legs, stable Rust
and the runner image. The results are one file in the Actions cache. GitHub lets
a pull request's run read only its own merge ref's caches and those of its base
and default branch, so another pull request's file never arrives; ``usable``
checks the ref in the file as well. A file that is missing, damaged or from
elsewhere reuses nothing. The images of the Windows and macOS legs and the
newest patch of Python and Node.js are not known in advance, so a result also
expires after a day.

**Trust.** Code in a pull request can write any result into its own merge ref's
cache, from a commit that a later one removes, so the final diff would not show
it. So a pull request from a fork restores, reuses and saves nothing, and runs
every job it needs: ci.yml's conditions say so, and ``may_reuse`` checks it
again. A branch of this repository needs write access. No pull request can write
main's results.

Standard library only. Every run first tests this script on made-up runs.
"""

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # -I leaves the script's folder out
import changed_jobs

LINUX, ARM, WINDOWS, MACOS = "ubuntu-24.04", "ubuntu-24.04-arm", "windows-2025", "macos-15"
LEGS = {
    "python": [{"os": LINUX, "python": "3.10"}, {"os": LINUX, "python": "3.14"}, {"os": LINUX, "python": "3.14t"},
               {"os": WINDOWS, "python": "3.14"}, {"os": MACOS, "python": "3.14"},
               {"os": WINDOWS, "python": "3.10", "full": True}, {"os": MACOS, "python": "3.10", "full": True}],
    "js": [{"os": LINUX, "node": "22"}, {"os": LINUX, "node": "26"}, {"os": WINDOWS, "node": "26"},
           {"os": MACOS, "node": "26"}, {"os": WINDOWS, "node": "22", "full": True},
           {"os": MACOS, "node": "22", "full": True}],
    "c": [{"os": LINUX}, {"os": WINDOWS}, {"os": MACOS}, {"os": ARM, "full": True}],
    "dotnet": [{"os": LINUX}, {"os": WINDOWS}, {"os": MACOS}, {"os": ARM, "full": True}],
}
FULL_RUNS = {"schedule", "workflow_dispatch"}
# semver, bench and behaviour compare with the base commit, and deny with today's advisories.
NEVER_REUSED = {"semver", "bench", "behaviour", "deny"}
# identical-output compares these jobs' transcripts.
COMPARED = {"rust", "mcp", *LEGS}
MAIN = "refs/heads/main"
DAY = datetime.timedelta(days=1)


def legs(event):
    return {job: [{key: value for key, value in leg.items() if key != "full"}
                  for leg in all_legs if event in FULL_RUNS or not leg.get("full")]
            for job, all_legs in LEGS.items()}


def input_hashes(files, workflow, event, stamp):
    """Each job's inputs as one hash. files are (path, blob id) pairs, stamp the toolchain and image."""
    header, jobs = workflow.split("\njobs:\n", 1)
    parts = re.split(r"^  ([\w-]+):\n", jobs, flags=re.M)[1:]
    inputs = {name: [header, body, json.dumps(legs(event).get(name)), stamp] for name, body in zip(parts[::2], parts[1::2])}
    for path, blob in sorted(files):
        # The parts of these two files that matter to a job are its definition and the paths chosen here.
        if path not in (".github/workflows/ci.yml", "scripts/changed_jobs.py"):
            for job in changed_jobs.jobs_for([path]) & set(inputs):
                inputs[job].append(f"{path} {blob}")
    return {job: hashlib.sha256("\0".join(lines).encode()).hexdigest() for job, lines in inputs.items()}


def usable(text, ref, now):
    """The passed results in a results file that this run may use: {input hash: time}."""
    try:
        data = json.loads(text)
        if data["ref"] not in (ref, MAIN):
            return {}
        return {key: at for key, at in data["passed"].items() if now - datetime.datetime.fromisoformat(at) < DAY}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def may_reuse(event, own_branch, stamp):
    """Whether this run may reuse results: ci.yml sets own_branch to "true" for a branch of this repository."""
    return event == "pull_request" and own_branch == "true" and bool(stamp)


def reused(needed, hashes, passed):
    """The needed jobs whose result on the same inputs is known."""
    reuse = {job for job in needed - NEVER_REUSED if hashes.get(job) in passed}
    if "identical-output" in needed - reuse:
        reuse -= {"rust", "mcp"}  # it needs their transcripts
    return reuse


def judge(needed, reuse, results):
    """The jobs that did not pass, with their results."""
    needed = {*needed, "changes", "consistency"}
    return {job: result for job, result in results.items()
            if result != "success" and not (result == "skipped" and (job not in needed or job in reuse))}


def record(results, bad, hashes, passed, now):
    """The results to remember: those already known, and the jobs that passed in this run."""
    won = {job for job, result in results.items() if result == "success"} - NEVER_REUSED
    if "identical-output" in bad:
        won -= COMPARED  # their transcripts were not compared
    return {**passed, **{hashes[job]: now.isoformat() for job in won if job in hashes}}


def self_test():
    workflow = "env: 1\njobs:\n  rust:\n    a\n  js:\n    b\n  fuzz:\n    c\n  cli:\n    d\n  semver:\n    e\n"
    files = [("README.md", "1"), ("bindings/js/a.js", "1"), ("crates/core/src/date.rs", "1"), ("fuzz/a.rs", "1")]
    now = datetime.datetime(2026, 12, 28, tzinfo=datetime.timezone.utc)
    pull = "refs/pull/1/merge"

    def hashes(changed=None, workflow=workflow, event="pull_request", stamp="rust 1"):
        return input_hashes([(path, "2" if path == changed else blob) for path, blob in files], workflow, event, stamp)

    needed = {"rust", "js", "fuzz", "cli", "semver"}
    passed = record(dict.fromkeys(needed, "success"), {}, hashes(), {}, now)
    known = usable(json.dumps({"ref": pull, "passed": passed}), pull, now)

    def hits(**changes):
        return reused(needed, hashes(**changes), known)

    # An unrelated change hits; a changed input, definition, toolchain or header misses.
    assert hits() == hits(changed="README.md") == {"rust", "js", "fuzz", "cli"}, hits()
    assert hits(changed="fuzz/a.rs") == {"rust", "js", "cli"}
    assert hits(changed="bindings/js/a.js") == {"fuzz", "cli"}
    assert hits(changed="crates/core/src/date.rs") == hits(stamp="rust 2") == hits(workflow="x" + workflow) == set()
    assert hits(workflow=workflow.replace("    c\n", "    c2\n")) == {"rust", "js", "cli"}
    assert "js" not in hits(event="schedule") and "rust" in hits(event="schedule")
    # A failed, cancelled or skipped job writes nothing, nor does one whose transcript was not compared.
    for result in ("failure", "cancelled", "skipped"):
        assert not record({"fuzz": result}, {"fuzz": result}, hashes(), {}, now)
    lost = record({"rust": "success", "js": "success", "fuzz": "success"}, {"identical-output": "skipped"}, hashes(), {}, now)
    assert reused(needed, hashes(), lost) == {"fuzz"}
    # Main's results count. Another pull request's, a damaged file's and yesterday's do not.
    text = json.dumps({"ref": MAIN, "passed": passed})
    assert usable(text, pull, now) == passed and usable(text, pull, now + DAY) == {}
    assert usable(json.dumps({"ref": "refs/pull/2/merge", "passed": passed}), pull, now) == {}
    for damaged in ("", "[]", "{}", '{"ref": "refs/heads/main", "passed": [1]}', '{"ref": "refs/heads/main", "passed": {"a": 1}}'):
        assert usable(damaged, pull, now) == {}, damaged
    # identical-output needs the reference transcripts of this run, unless its own result is reused.
    every = {"rust", "mcp", "js", "identical-output"}
    assert reused(every, {job: job for job in every}, {"rust", "mcp", "js"}) == {"js"}
    assert reused(every, {job: job for job in every}, every) == every
    # A fork, a run on main, and a run that does not know its toolchain reuse nothing.
    assert may_reuse("pull_request", "true", "rust 1")
    for refused in (("pull_request", "false", "rust 1"), ("pull_request", None, "rust 1"), ("pull_request", "true", ""),
                    ("push", "true", "rust 1"), ("schedule", "true", "rust 1"), ("workflow_dispatch", "true", "rust 1")):
        assert not may_reuse(*refused), refused
    # Every step that restores or saves a cache checks where the pull request comes from, or runs only on main.
    steps = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8").split("      - uses: actions/cache/")[1:]
    own, main_only = "head.repo.full_name == github.repository", "if: github.event_name == 'push'"
    assert len(steps) == 5 and all(own in head or main_only in head for head in (step.split("with:")[0] for step in steps))
    # A job that is skipped passes only when it was reused or not needed.
    results = {"changes": "success", "consistency": "success", "rust": "success", "js": "skipped", "dbt": "skipped"}
    assert judge({"rust", "js"}, {"js"}, results) == {}
    assert judge({"rust", "js"}, set(), results) == {"js": "skipped"}
    assert judge({"rust", "js"}, {"js"}, {**results, "js": "failure"}) == {"js": "failure"}
    assert judge({"rust"}, set(), {**results, "consistency": "skipped"}) == {"consistency": "skipped"}
    assert judge(set(), set(), {"changes": "failure", "rust": "skipped"}) == {"changes": "failure"}
    # A full run has every leg; the others have the oldest and newest version on Linux.
    assert [len(legs("schedule")[job]) for job in LEGS] == [7, 6, 4, 4]
    assert [len(legs("pull_request")[job]) for job in LEGS] == [5, 4, 3, 3]
    assert "full" not in json.dumps(legs("schedule"))


def current_hashes(event):
    tree = subprocess.run(["git", "ls-tree", "-r", "-z", "HEAD"], cwd=ROOT, capture_output=True, check=True)
    entries = [entry.split("\t", 1) for entry in tree.stdout.decode().split("\0") if entry]
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    return input_hashes([(path, meta) for meta, path in entries], workflow, event, os.environ["STAMP"])


def plan(event, base, known):
    files = changed_jobs.changed(base, "HEAD")
    needed = set(changed_jobs.ALL.split()) if files is None else changed_jobs.jobs_for(files)
    needed -= {"verification"} if event == "pull_request" else {"verification", "semver"}
    hashes = current_hashes(event)
    allowed = may_reuse(event, os.environ.get("MAY_REUSE"), os.environ["STAMP"])
    reuse = reused(needed, hashes, known) if allowed else set()
    run = needed - reuse
    counts = {job: len(rows) if job in run else 0 for job, rows in legs(event).items()}
    return {"needed": sorted(needed), "reused": sorted(reuse), "jobs": sorted(run), "legs": legs(event),
            "transcripts": counts, "hashes": hashes}


def main():
    changed_jobs.self_test()
    self_test()
    path = Path(os.environ["RESULTS"])
    now = datetime.datetime.now(datetime.timezone.utc)
    ref = os.environ["GITHUB_REF"]
    known = usable(path.read_text(encoding="utf-8") if path.is_file() else "", ref, now)
    if sys.argv[1] == "plan":
        for name, value in plan(os.environ["EVENT"], os.environ.get("BASE", ""), known).items():
            print(f"{name}={json.dumps(value)}")
        return 0
    needs = json.loads(os.environ["NEEDS"])
    results = {name: need["result"] for name, need in needs.items()}
    if results["changes"] == "success":
        needed, reuse, hashes = (json.loads(needs["changes"]["outputs"][name]) for name in ("needed", "reused", "hashes"))
    else:
        needed, reuse, hashes = [], [], {}  # judge reports the changes job itself
    bad = judge(needed, reuse, results)
    path.write_text(json.dumps({"ref": ref, "passed": record(results, bad, hashes, known, now)}), encoding="utf-8")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print(f"bad={', '.join(sorted(bad))}", file=out)
    for name, result in sorted(results.items()):
        print(f"{name}: {'reused' if result == 'skipped' and name in reuse else result}")
    print(f"Not passed: {bad}" if bad else "Every job passed, was reused or was not needed")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
