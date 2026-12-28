# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Finds flaky tests in the CI runs of the last days, and runs one test many times.

- ``report`` reads the runs and prints what it found. ``--write-issue`` (which
  flaky-tests.yml passes) also opens or updates the one tracking issue.
- ``deflake`` is what deflake.yml runs after the build: the test SUITE and TEST,
  RUNS times in a row. All three come from the environment.

A test is **flaky** when its job failed and passed on the same commit. The commit
is the one the job checked out, so a pull request's runs before and after main
moved do not count as the same. A skipped job (a reused result) is not a pass.
Cancelled runs are not read. Runner and network failures, and random-input tests
that printed a failing input, are listed apart.

Log text is data. Needs git and the GitHub CLI, signed in. Standard library only.
Run with ``python -I scripts/flaky.py``, and ``--self-test`` to test it on made-up runs.
"""

import argparse
import base64
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # -I leaves the script's folder out

TITLE = "Flaky tests"
AUTHOR = "github-actions[bot]"
MARKER = "<!-- known-flaky {} -->"
PYTHON_TESTS = "bindings/python/tests"
SUITES = ("rust", "python", "js", "site")  # the suites deflake can run one test of

NETWORK = re.compile(
    r"Could not resolve host|ECONNRESET|ETIMEDOUT|ENOTFOUND|EAI_AGAIN|Connection (reset|refused|timed out)|"
    r"TLS handshake|error sending request|\[TIMEOUT\]|502 Bad Gateway|503 Service Unavailable|504 Gateway|"
    r"429 Too Many Requests|received a shutdown signal|lost communication with the server", re.I)
# What proptest, Hypothesis, fast-check and libFuzzer print with a failing input.
RANDOM = re.compile(r"minimal failing input:|Falsifying example|Counterexample:|Test unit written to")
SAVE = {
    "rust": "the test's .proptest-regressions file in crates/core/tests/",
    "python": "an @example of the property in bindings/python/tests/test_properties.py",
    "js": "an examples entry of the property in bindings/js/test/properties.test.js",
    None: "a regression test in crates/core/tests/ (fuzz/README.md)",
}


def failed_tests(lines):
    """The (suite, test) pairs that a log says failed. lines are without times and colours."""
    found, binary, at, tap = [], None, None, None
    dotnet = any("tests passed with fiscalclock" in line for line in lines)
    for line in lines:
        if match := re.match(r"\s*Running (?:unittests )?(\S+\.rs) \(", line):
            binary = match[1].replace("\\", "/")
        elif (match := re.fullmatch(r"test (\S+)(?: - should panic)? \.\.\. FAILED", line)) and binary:
            found.append(("rust", f"{binary}::{match[1]}"))
        elif match := re.match(r"(?:FAIL|ERROR): (test\w*) \((test_\w+(?:\.\w+)+)\)", line):
            name, where = match[1], match[2]
            found.append(("python", where if where.endswith(f".{name}") else f"{where}.{name}"))
        elif match := re.fullmatch(r"test at (\S+\.[jt]s):\d+:\d+", line):
            at = match[1].replace("\\", "/")
        elif at and (match := re.fullmatch(r"\s*✖ (.+) \([\d.]+m?s\)", line)):
            found.append(("site-unit" if at.startswith("tests/") else "js", f"{at}::{match[1]}"))
            at = None
        elif match := re.match(r"\s*not ok \d+ - (.+)", line):  # node 22 reports in TAP
            tap = match[1]
        elif tap and (match := re.fullmatch(r"\s*location: '(?:.*?/)??((?:test|tests/unit)/[\w.-]+\.[jt]s):\d+:\d+'", line)):
            found.append(("site-unit" if match[1].startswith("tests/") else "js", f"{match[1]}::{tap}"))
            tap = None
        elif match := re.match(r"\s+\d+\) \[checks\] › (\S+?):\d+:\d+ › (.+?)(?: ─+)?\s*$", line):
            found.append(("site", f"{match[1].replace(chr(92), '/').removeprefix('tests/')} › {match[2]}"))
        elif match := re.match(r"\s*--- FAIL: (Test\S+)", line):
            found.append(("go", match[1]))
        elif dotnet and (match := re.fullmatch(r"FAIL: (.+)", line)):
            found.append(("dotnet", match[1]))
    return list(dict.fromkeys(found))


def real(suite, test):
    """Whether the repository's sources have this test."""
    def has(path, pattern):
        file = ROOT / path
        return file.resolve().is_relative_to(ROOT) and file.is_file() and bool(re.search(pattern, file.read_text(encoding="utf-8")))

    if suite == "rust":
        path, _, name = test.partition("::")
        listed = subprocess.run(["git", "ls-files", "-z", "--", f":(glob)**/{path}"], cwd=ROOT, capture_output=True)
        last = re.escape(name.rsplit("::", 1)[-1])
        return bool(name) and any(has(file, rf"\bfn {last}\b") for file in listed.stdout.decode().split("\0") if file)
    if suite == "python":
        module, _, rest = test.partition(".")
        return bool(rest) and has(f"{PYTHON_TESTS}/{module}.py", rf"\bdef {re.escape(rest.rsplit('.', 1)[-1])}\(")
    if suite in ("js", "site-unit", "site"):
        path, _, name = test.partition(" › " if suite == "site" else "::")
        folder, files = {"js": ("bindings/js/", r"test/[\w.-]+\.test\.js"), "site-unit": ("website/", r"tests/unit/[\w.-]+\.test\.ts"),
                         "site": ("website/tests/", r"[\w.-]+\.spec\.ts")}[suite]
        return bool(name and re.fullmatch(files, path)) and has(folder + path, re.escape(name.rsplit(" › ", 1)[-1]))
    if suite == "dotnet":
        return has("bindings/dotnet/tests/Program.cs", rf'\("{re.escape(test)}",')
    return False


def tracking_issue(repo, gh):
    """The open issue that flaky-tests.yml wrote, or None. Anyone can open an issue
    with this title, so only the workflow's own account counts."""
    found = json.loads(gh("api", f"repos/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100"))
    return next((issue for issue in found if issue["title"] == TITLE and issue["user"]["login"] == AUTHOR
                 and "pull_request" not in issue), None)


def known_in(body):
    """The tests that an issue body lists as flaky. Only the exact marker lines
    count, and only for tests that exist."""
    found = set()
    for line in body.splitlines():
        if match := re.fullmatch(r'<!-- known-flaky (\["[a-z-]+", ".*"\]) -->', line):
            try:
                suite, test = json.loads(match[1])
                if real(suite, test):
                    found.add((suite, test))
            except (ValueError, TypeError):
                pass
    return found


def known_flaky(repo, gh):
    """known_in the tracking issue, and nothing when it cannot be read."""
    try:
        issue = tracking_issue(repo, gh)
        return known_in(issue["body"] or "") if issue else set()
    except Exception as error:  # the failure report must work without this
        print(f"the list of flaky tests was not read: {error}", file=sys.stderr)
        return set()


# Reading the runs.

def tested_commit(log, run):
    """The commit that a job checked out."""
    if match := re.search(r"log -1 --format=%H\S*\r?\n\S+ '?([0-9a-f]{40})\b", log):
        return match[1]
    # Without a checkout, a pull request's runs cannot be compared with each other.
    return f"run {run['id']}" if run["event"].startswith("pull_request") else run["head_sha"]


def takes_inputs(run):
    """Whether a run was started by hand with inputs, which the API does not show."""
    import pr

    if run["event"] != "workflow_dispatch":
        return False
    try:
        source = base64.b64decode(pr.api(f"contents/{run['path']}?ref={run['head_sha']}")["content"]).decode("utf-8")
    except (pr.Stop, ValueError, KeyError):
        return True
    return bool(re.search(r"^  workflow_dispatch:[ \t]*\r?\n(?: *#.*\r?\n)*    inputs:", source, re.M))


def collect(days, now=None):
    """The failures of the last days, one dict per failed job and attempt, and the number of runs."""
    import pr

    now = now or datetime.datetime.now(datetime.timezone.utc)
    since = (now - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with ThreadPoolExecutor(6) as pool:
        # One query per day: GitHub returns at most 1,000 runs for one query.
        dates = [(now - datetime.timedelta(days=back)).strftime("%Y-%m-%d") for back in range(days + 1)]
        runs = [run for found in pool.map(lambda day: pr.pages(f"actions/runs?created={day}", "workflow_runs"), dates)
                for run in found if run["created_at"] >= since and run["event"] != "dynamic"
                and run["conclusion"] != "cancelled" and run["name"] not in ("deflake", "flaky-tests")]
        bad = [run for run in runs if run["conclusion"] in ("failure", "timed_out") or run["run_attempt"] > 1]
        commits = {(run["workflow_id"], run["head_sha"]) for run in bad}
        near = [run for run in runs if (run["workflow_id"], run["head_sha"]) in commits]
        jobs = {}  # keyed by name and start: an attempt that re-runs some jobs lists the others again
        listed = pool.map(lambda run: pr.pages(f"actions/runs/{run['id']}/jobs?filter=all", "jobs"), near)
        for run, found in zip(near, listed):
            for job in sorted(found, key=lambda job: job["run_attempt"]):
                if job["name"] != "ci-passed" and job["name"].rsplit(" / ", 1)[-1] != "report":
                    jobs.setdefault((run["id"], job["name"], job["started_at"]), (run, job))
        jobs = list(jobs.values())

        # Two manual runs with inputs may have done different work, so only one run's attempts are compared.
        apart = {run["id"] for run, manual in zip(near, pool.map(takes_inputs, near)) if manual}

        def same(one):
            return one[0]["workflow_id"], one[0]["head_sha"], one[1]["name"], one[0]["id"] if one[0]["id"] in apart else 0

        failed = [one for one in jobs if one[1]["conclusion"] in ("failure", "timed_out")]
        # A job that ran out of time ends as cancelled, like one that fail-fast stopped.
        stopped = [one for one in jobs if one[1]["conclusion"] == "cancelled"
                   and not any(other[0] is one[0] and other[1]["run_attempt"] == one[1]["run_attempt"] for other in failed)]
        wanted = {same(one) for one in failed + stopped}
        passed = [one for one in jobs if one[1]["conclusion"] == "success" and same(one) in wanted]
        # Not pr.job_log: a job that the runner lost has no log, and retrying each one takes too long here.
        flags = ["--allow-escape-sequences"] if "--allow-escape-sequences" in pr.gh("api", "--help") else []
        read = failed + stopped + passed
        logs = dict(zip((job["id"] for _, job in read), pool.map(
            lambda one: pr.gh("api", f"repos/{pr.REPO}/actions/jobs/{one[1]['id']}/logs", *flags, ok=False) or "", read)))

    passes = {(*same((run, job)), tested_commit(logs[job["id"]], run)) for run, job in passed}
    found = []
    for run, job in failed + stopped:
        log = logs[job["id"]]
        again = (*same((run, job)), tested_commit(log, run)) in passes
        cut = job["conclusion"] == "cancelled"
        if cut and not again:
            continue
        kinds = pr.failures_of(job, log, {"exists": lambda name: False, "read": lambda name: ""})
        lines = [line for section in pr.sections(log) for line in section[2]]
        tests = failed_tests(lines)
        inputs = [" ".join(lines[at:at + 2])[:300] for at, line in enumerate(lines) if RANDOM.search(line)][:3]
        network = not tests and any(NETWORK.search(line) for line in lines or log.splitlines()[-30:])
        if cut or network or (not tests and all(one["kind"] == "infrastructure" for one in kinds)):
            category = "infrastructure"
        elif inputs:
            # On a pull request a property that fails without ever passing is the change's own fault.
            if not (again or (run["head_branch"] == "main" and not run["event"].startswith("pull_request"))):
                continue
            category = "random"
        elif again:
            category = "flaky"
        else:
            continue
        found.append({
            "category": category, "tests": tests, "inputs": inputs,
            "job": f"{run['name']} / {job['name'].split(' (')[0]}",
            "step": next((one["step"] for one in kinds if one["step"]), "the whole job").split("@")[0],
            "os": ", ".join(job.get("labels") or ["unknown"]), "seen": (job["started_at"] or run["created_at"])[:10],
            "url": f"https://github.com/{pr.REPO}/actions/runs/{run['id']}/job/{job['id']}",
        })
    return found, len(runs)


def code(value):
    """Text from a log as a code span: it cannot mention anybody, link anything or end the span."""
    return "`" + re.sub(r"\s+", " ", str(value)).replace("`", "'").replace("@", "(at)")[:300] + "`"


def entries(found, category):
    """One line per test, or per job and step when the log names no test."""
    grouped = {}
    for one in found:
        if one["category"] == category:
            for key in (one["tests"] if category != "infrastructure" else []) or [(None, f"{one['job']}: {one['step']}")]:
                grouped.setdefault(key, []).append(one)
    out = []
    for (suite, name), ones in sorted(grouped.items(), key=lambda item: (-len(item[1]), str(item[0]))):
        seen = sorted(one["seen"] for one in ones)
        systems = sorted({one["os"] for one in ones}) + (["browser chromium"] if suite == "site" else [])
        links = " ".join(f"[{number}]({one['url']})" for number, one in enumerate(ones[-5:], 1))
        where = f"{code(f'{suite} {name}')} in {code(ones[0]['job'])}" if suite else f"{code(name)} (the log names no test)"
        line = (f"- {where}: {len(ones)} failure{'s' * (len(ones) > 1)} on {code(', '.join(systems))}; "
                f"first {seen[0]}, last {seen[-1]}; {links}")
        if category == "random":
            line += f"\n  - Save the failing input as a permanent regression test: {SAVE.get(suite, SAVE[None])}."
            line += "".join(f"\n  - {code(value)}" for value in dict.fromkeys(v for one in ones for v in one["inputs"]))
        out.append(line)
    return out


def body(found, runs, days, today):
    parts = [f"The `flaky-tests` workflow wrote this issue (`scripts/flaky.py`) and rewrites it each week, so do not edit it. "
             f"Read on {today}: {runs} runs of the last {days} days."]
    if not found:
        parts.append("Nothing to report.")
    for category, heading in [
        ("flaky", "Flaky: failed and passed on the same commit"),
        ("random", "Random-input tests that found a failing case (not flaky)"),
        ("infrastructure", "Runner or network failures (not flaky)"),
    ]:
        lines = entries(found, category)
        if lines:
            more = [f"- {len(lines) - 40} more, not shown."] if len(lines) > 40 else []
            parts.append(f"## {heading}\n\n" + "\n".join(lines[:40] + more))
    known = sorted({test for one in found if one["category"] == "flaky" for test in one["tests"]})
    if markers := [MARKER.format(json.dumps(list(test)).replace("<", "\\u003c").replace(">", "\\u003e").replace("@", "\\u0040"))
                   for test in known]:
        parts.append("\n".join(markers))
    return "\n\n".join(parts) + "\n"


def write_issue(found, text):
    """Updates the open issue, or opens one when a test failed by chance. Editing
    a body notifies nobody."""
    import pr

    issue = tracking_issue(pr.REPO, pr.gh)
    if issue:
        pr.gh("issue", "edit", str(issue["number"]), "--repo", pr.REPO, "--body", text)
    elif any(one["category"] != "infrastructure" for one in found):
        pr.gh("issue", "create", "--repo", pr.REPO, "--title", TITLE, "--body", text)
    else:
        print("no flaky test and no open issue: none is opened", file=sys.stderr)


# Running one test many times.

def output(argv, cwd=ROOT):
    """A command's success, and what it printed."""
    try:
        ran = subprocess.run(argv, cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL, timeout=1800)
    except subprocess.TimeoutExpired as hung:  # a hang is a failure to count, not a crash
        return False, (hung.stdout or b"").decode("utf-8", "replace") + "\nstopped after 30 minutes"
    return ran.returncode == 0, (ran.stdout + ran.stderr).decode("utf-8", "replace")


def rust_tests(test):
    """{test id: (command, folder, what a pass prints)} of the test binaries that can hold this test."""
    path, _, name = test.partition("::")
    listed = subprocess.run(["git", "ls-files", "-z", "--", f":(glob)**/{path}"], cwd=ROOT, capture_output=True)
    found = {}
    for file in filter(None, listed.stdout.decode().split("\0")):
        package = ROOT / file.removesuffix(path)
        manifest = tomllib.loads((package / "Cargo.toml").read_text(encoding="utf-8"))["package"]["name"]
        target = ["--test", Path(path).stem] if path.startswith("tests/") else ["--lib" if path.endswith("lib.rs") else "--bins"]
        built = subprocess.run(["cargo", "test", "--release", "--locked", "-p", manifest, *target, "--no-run",
                                "--message-format=json"], cwd=ROOT, stdout=subprocess.PIPE, check=True)
        for line in built.stdout.decode("utf-8").splitlines():
            message = json.loads(line)
            if message.get("reason") == "compiler-artifact" and message.get("executable") and message["profile"]["test"]:
                _, names = output([message["executable"], "--list"], package)
                for one in re.findall(r"^(\S+): test\r?$", names, re.M):
                    # shortcut: two packages with the same file and test name run only the last one.
                    found[f"{path}::{one}"] = ([message["executable"], one, "--exact"], package, r"\b1 passed")
    return found


def python_tests(test):
    folder = ROOT / PYTHON_TESTS
    script = ("import unittest\ndef walk(s):\n    for t in s:\n"
              "        yield from walk(t) if isinstance(t, unittest.TestSuite) else [t]\n"
              "for t in walk(unittest.defaultTestLoader.discover('.')): print(t.id())")
    ok, names = output([sys.executable, "-c", script], folder)
    if not ok:
        sys.exit(f"unittest could not list the tests:\n{names}")
    return {one: ([sys.executable, "-m", "unittest", one], folder, r"Ran 1 test[^\n]*\s+OK(?!.*skipped)")
            for one in names.split()}


def js_tests(test):
    folder, found = ROOT / "bindings/js", {}
    node = shutil.which("node")
    for file in sorted(folder.glob("test/*.test.js")):
        path = file.relative_to(folder).as_posix()
        _, names = output([node, "--test", "--test-reporter=tap", path], folder)
        for name in re.findall(r"^# Subtest: (.+?)\r?$", names, re.M):
            pattern = f"^{re.escape(name)}$"
            found[f"{path}::{name}"] = ([node, "--test", "--test-reporter=tap", f"--test-name-pattern={pattern}", path],
                                        folder, r"(?m)^# pass 1\b")
    return found


def site_tests(test):
    folder, found = ROOT / "website", {}
    # node runs Playwright itself: npx is a .cmd file on Windows, and cmd.exe would read the test's title.
    command = [shutil.which("node"), "node_modules/@playwright/test/cli.js", "test", "--project=checks"]
    ok, names = output([*command, "--list"], folder)
    if not ok:
        sys.exit(f"Playwright could not list the tests:\n{names}")
    for path, line, name in re.findall(r"^\s+\[checks\] › (\S+?):(\d+):\d+ › (.+?)\r?$", names, re.M):
        path = path.replace("\\", "/")
        found[f"{path} › {name}"] = ([*command, f"{path}:{line}", "--grep", f"{re.escape(name)}$", "--workers=1",
                                      "--retries=0", "--reporter=list", "--trace=retain-on-failure"], folder, r"\b1 passed")
    return found


LISTS = {"rust": rust_tests, "python": python_tests, "js": js_tests, "site": site_tests}


def deflake(suite, test, runs, lists=LISTS, run=output, out=ROOT / "deflake"):
    """Runs one test runs times, one after the other. Returns the exit code."""
    if suite not in SUITES:
        sys.exit(f"unknown suite: {suite!r}")
    if not re.fullmatch(r"[1-9]|[1-4]\d|50", runs):
        sys.exit(f"runs must be 1 to 50, not {runs!r}")
    found = lists[suite](test)
    if test not in found:
        sys.exit(f"there is no {suite} test {test!r}. The tests are:\n" + "\n".join(sorted(found)))
    command, folder, passes = found[test]
    out.mkdir(exist_ok=True)
    failed = 0
    for number in range(1, int(runs) + 1):
        ok, text = run(command, folder)
        if ok and not re.search(passes, text):
            sys.exit(f"the test did not run (skipped or ignored), so this proves nothing:\n{text}")
        print(f"run {number}: {'passed' if ok else 'FAILED'}", flush=True)
        if not ok:
            failed += 1
            if failed == 1:
                (out / "first-failure.log").write_text(f"run {number}\n{text}", encoding="utf-8")
                if suite == "site" and (folder / "test-results").is_dir():
                    shutil.copytree(folder / "test-results", out / "test-results", dirs_exist_ok=True)
    summary = f"{code(f'{suite} {test}')}: {failed} of {runs} runs failed ({100 * failed / int(runs):.0f}%)"
    print(summary)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(summary + "\n")
    return 1 if failed else 0


# The self-test.

def self_test():
    import pr

    # Each tool's way of naming a failed test.
    assert failed_tests(["     Running tests/conformance.rs (target/release/deps/conformance-1)",
                         "test every_conformance_vector_passes ... FAILED", "test other ... ok"]) == [
        ("rust", "tests/conformance.rs::every_conformance_vector_passes")]
    assert failed_tests(["FAIL: test_x (test_api.Api.test_x)", "ERROR: test_y (test_api.Api)"]) == [
        ("python", "test_api.Api.test_x"), ("python", "test_api.Api.test_y")]
    assert failed_tests(["test at test\\api.test.js:5:1", "✖ parse works (1.5ms)"]) == [("js", "test/api.test.js::parse works")]
    assert failed_tests(["not ok 27 - parse works", "  ---", "  location: 'bindings/js/test/api.test.js:5:1'"]) == [
        ("js", "test/api.test.js::parse works")]
    assert failed_tests(["  1) [checks] › tests/a11y.spec.ts:3:1 › page is fine ───────"]) == [("site", "a11y.spec.ts › page is fine")]
    assert failed_tests(["FAIL: every conformance case", "0 of 1 tests passed with fiscalclock 1"]) == [
        ("dotnet", "every conformance case")]
    assert failed_tests(["--- FAIL: TestX (0.00s)"]) == [("go", "TestX")]

    flaky_test = ("rust", "tests/conformance.rs::every_conformance_vector_passes")
    assert real(*flaky_test) and real("python", "test_conformance.Conformance.test_every_case_passes")
    assert real("js", "test/conformance.test.js::every conformance case passes") and real("dotnet", "every conformance case")
    for unreal in (("rust", "tests/conformance.rs::no_such_test"), ("rust", "../x.rs::main"), ("python", "test_no.A.test_b"),
                   ("js", "../../README.md::fiscalclock"), ("site", "a11y.spec.ts › no such title"), ("shell", "rm")):
        assert not real(*unreal), unreal

    # A made-up week of runs.
    def log(commit, *lines):
        stamp = "2026-12-27T00:00:02.0Z "
        head = ["##[group]Run actions/checkout", f"[command]/usr/bin/git log -1 --format=%H", commit,
                "##[group]Run tests", "##[endgroup]", *lines, "##[error]Process completed with exit code 1."]
        return "\n".join(stamp + line for line in head)

    def run(number, sha="a", event="pull_request", branch="b", attempt=1, conclusion="failure", workflow="ci"):
        return {"id": number, "name": workflow, "workflow_id": workflow, "head_sha": sha, "head_branch": branch, "event": event,
                "run_attempt": attempt, "conclusion": conclusion, "created_at": "2026-12-27T00:00:00Z", "path": workflow}

    def job(number, name="rust", conclusion="failure", step="Tests", attempt=1):
        return {"id": number, "name": name, "conclusion": conclusion, "run_attempt": attempt, "labels": ["ubuntu-24.04"],
                "started_at": f"2026-12-27T0{attempt}:00:01Z", "completed_at": "2026-12-27T00:00:09Z",
                "steps": [{"name": step, "conclusion": conclusion, "started_at": "2026-12-27T00:00:00Z",
                           "completed_at": "2026-12-27T00:00:09Z"}]}

    rust = ["     Running tests/conformance.rs (target/release/deps/conformance-1)",
            "test every_conformance_vector_passes ... FAILED"]
    proptest = ["     Running tests/properties.rs (target/release/deps/properties-1)", "test shifts ... FAILED",
                "minimal failing input: n = 3, who = @someone `x`"]
    one, two = "1" * 40, "2" * 40
    runs, jobs, logs = [], {}, {}

    def add(found_run, *found):
        runs.append(found_run)
        jobs[found_run["id"]] = [job_ for job_, _ in found]
        logs.update({job_["id"]: text for job_, text in found if text})

    # 1: failed, then passed on a re-run. Flaky.
    add(run(1, "r1", attempt=2, conclusion="success"), (job(10), log(one, *rust)),
        (job(11, conclusion="success", attempt=2), log(one)))
    # 2: the same branch head passed in another run, on a newer merge commit. Not flaky.
    add(run(2, "r2"), (job(20), log(one, *rust)))
    add(run(3, "r2", conclusion="success"), (job(30, conclusion="success"), log(two)))
    # 4: a pass in another run of the same commit. Flaky, with no test named.
    add(run(4, "r4", event="push", branch="main"), (job(40, "bench", step="Benchmarks"), log(one, "slow")))
    add(run(5, "r4", event="schedule", branch="main", conclusion="success"), (job(50, "bench", "success"), log(one)))
    # 6: cancelled runs are not read, and a reused (skipped) job is no pass.
    add(run(6, "r6", conclusion="cancelled"), (job(60), log(one, *rust)))
    add(run(7, "r7"), (job(70), log(one, *rust)))
    add(run(8, "r7", conclusion="success"), (job(80, conclusion="skipped"), None))
    # 9: a tool that could not be installed, and a network error. Infrastructure.
    add(run(9, "r9"), (job(90, "msrv", step="Install Rust"), log(one, "no")))
    add(run(91, "r91"), (job(910, "deny", step="Dependencies meet deny.toml"), log(one, "Could not resolve host: x")))
    # 12: a property test found a case, and passed on the same commit with other inputs. Not flaky.
    add(run(12, "r12", attempt=2, conclusion="success"), (job(120), log(one, *proptest)),
        (job(121, conclusion="success", attempt=2), log(one)))
    # 13: a property test that only ever failed on a pull request is that change's fault.
    add(run(13, "r13"), (job(130), log(one, *proptest)))

    # 14 and 16: manual runs of one commit. With inputs they may differ; without, they are the same work.
    for number, workflow in ((14, "given"), (16, "plain")):
        add(run(number, workflow, event="workflow_dispatch", workflow=workflow), (job(number * 10), log(one, "no")))
        add(run(number + 1, workflow, event="workflow_dispatch", conclusion="success", workflow=workflow),
            (job(number * 10 + 10, conclusion="success"), log(one)))
    sources = {"given": "  workflow_dispatch:\n    inputs:\n", "plain": "  workflow_dispatch:\n"}

    state = {"issues": [], "asked": []}

    def fake(*args, ok=True):
        if args == ("api", "--help"):
            return ""
        if args[0] == "issue":
            state["asked"].append(args)
            return ""
        path = args[-1] if not args[-1].startswith("--") else args[-3]
        path = next(a for a in args if a.startswith(f"repos/{pr.REPO}/")).removeprefix(f"repos/{pr.REPO}/")
        if match := re.match(r"contents/(\w+)", path):
            return json.dumps({"content": base64.b64encode(sources[match[1]].encode()).decode()})
        if path.startswith("actions/runs?"):
            day = path.split("created=")[1].split("&")[0]
            return json.dumps([{"workflow_runs": [r for r in runs if r["created_at"].startswith(day)]}])
        if match := re.match(r"actions/runs/(\d+)/jobs", path):
            return json.dumps([{"jobs": jobs[int(match[1])]}])
        if match := re.match(r"actions/jobs/(\d+)/logs", path):
            return logs[int(match[1])]
        return json.dumps(state["issues"])

    real_gh, pr.gh = pr.gh, fake
    try:
        found, total = collect(7, datetime.datetime(2026, 12, 28, tzinfo=datetime.timezone.utc))
        got = sorted((one["category"], int(one["url"].rsplit("/", 1)[1])) for one in found)
        assert total == len(runs) - 1 and got == [("flaky", 10), ("flaky", 40), ("flaky", 160),
                                                   ("infrastructure", 90), ("infrastructure", 910), ("random", 120)], got
        text = body(found, total, 7, "2026-12-28")
        assert "@" not in text and "(at)someone" in text and "proptest-regressions" in text, text
        assert "browser" not in text and "(the log names no test)" in text and "workflow wrote this issue" in text
        assert known_in(text) == {flaky_test}, known_in(text)
        nothing = body([], 3, 7, "2026-12-28")
        assert "Nothing to report." in nothing and not known_in(nothing)

        # The issue: none is opened for nothing, or for the runner's faults alone.
        write_issue([], nothing)
        write_issue([one for one in found if one["category"] == "infrastructure"], text)
        assert not state["asked"], state["asked"]
        write_issue(found, text)
        assert state["asked"][-1][:2] == ("issue", "create")
        mine = {"number": 5, "title": TITLE, "user": {"login": AUTHOR}, "body": text}
        state["issues"] = [mine]
        write_issue([], nothing)
        assert state["asked"][-1][:3] == ("issue", "edit", "5")

        # What pr.py trusts: only the workflow's issue, only real tests, and nothing without GitHub.
        assert known_flaky(pr.REPO, fake) == {flaky_test}
        for change in ({"user": {"login": "someone"}}, {"title": "Flaky tests!"}, {"pull_request": {}}, {"body": None},
                       {"body": '<!-- known-flaky ["rust", "tests/conformance.rs::nope"] -->\nx <!-- known-flaky '
                                '["python", "test_api.A.test_b"] -->\n<!-- known-flaky ["rust", 1] -->'}):
            state["issues"] = [{**mine, **change}]
            assert known_flaky(pr.REPO, fake) == set(), change
    finally:
        pr.gh = real_gh

    def offline(*args, ok=True):
        raise OSError("no network")

    assert known_flaky(pr.REPO, offline) == set()

    # Deflake refuses bad input, counts failures and keeps the first one.
    results = iter([(True, "1 passed"), (False, "boom one"), (False, "boom two")])
    lists = {"rust": lambda test: {"a": (["x"], ROOT, "1 passed")}}
    saved = os.environ.pop("GITHUB_STEP_SUMMARY", None)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        out = Path(folder)
        for bad in (("rust", "b", "1"), ("rust", "a; rm -rf /", "1"), ("rust", "a", "0"), ("rust", "a", "51"),
                    ("rust", "a", "5\n"), ("sh", "a", "1")):
            try:
                deflake(*bad, lists=lists, run=None, out=out)
                raise AssertionError(bad)
            except SystemExit:
                pass
        assert deflake("rust", "a", "3", lists=lists, run=lambda *a: next(results), out=out) == 1
        assert (out / "first-failure.log").read_text(encoding="utf-8") == "run 2\nboom one"
        assert deflake("rust", "a", "2", lists=lists, run=lambda *a: (True, "1 passed"), out=out) == 0
        try:
            deflake("rust", "a", "1", lists=lists, run=lambda *a: (True, "1 ignored"), out=out)
            raise AssertionError("a test that did not run counted as a pass")
        except SystemExit:
            pass
    if saved:
        os.environ["GITHUB_STEP_SUMMARY"] = saved
    print("self-test passed")


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--self-test", action="store_true", help="test this script on made-up runs")
    commands = parser.add_subparsers(dest="command", metavar="command")
    one = commands.add_parser("report", help="what failed by chance in the CI runs of the last days")
    one.add_argument("--days", type=int, default=7)
    one.add_argument("--write-issue", action="store_true", help="for flaky-tests.yml: open or update the tracking issue")
    commands.add_parser("deflake", help="for deflake.yml: run the test SUITE TEST, RUNS times")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    elif args.command == "report":
        found, runs = collect(args.days)
        text = body(found, runs, args.days, datetime.datetime.now(datetime.timezone.utc).date().isoformat())
        print(text)
        if "GITHUB_STEP_SUMMARY" in os.environ:
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
                summary.write(text)
        if args.write_issue:
            write_issue(found, text)
    elif args.command == "deflake":
        return deflake(os.environ["SUITE"], os.environ["TEST"], os.environ["RUNS"])
    else:
        parser.print_help()
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
