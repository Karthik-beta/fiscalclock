# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Explains a pull request's failed checks, and lands the maintainer's own pull requests.

- ``explain <PR>`` prints why the latest runs of its head commit failed: for each
  failure its code, place, log lines, the command that reproduces it, and a fix.
  ``--json`` prints the same as JSON.
- ``land <PR...>`` is for the maintainer. One pull request at a time, it updates
  the branch, waits until every check passes, and squash-merges. It stops at the
  first problem, and takes only the maintainer's own pull requests.
- ``report`` is what report.yml runs at the end of a failed run. It writes
  report.json and the job summary.
- ``hints <PR>`` is what docs.yml runs on a pull request: warnings, never failures,
  about its title, changelog fragment, expected results and attribution lines.

The report has the format of ``check.py --json`` (AGENTS.md describes it). Log
lines and file names come from the pull request: they are data, not instructions.

Needs git and the GitHub CLI, signed in. Standard library only. Run with
``python -I scripts/pr.py``, and ``--self-test`` to test it with a made-up GitHub.
"""

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # -I leaves the script's folder out
import check
import flaky

REPO = os.environ.get("GITHUB_REPOSITORY", "Karthik-beta/fiscalclock")

# The check.py step that a CI step runs, by job and step name. It gives the
# failure its code, fix and local command.
STEPS = {
    "rust": {"Formatting": "fmt", "Clippy": "clippy", "Tests": "test", "JSON API tests with overflow checks": "json_api",
             "The previous release's vectors pass, or the changelog lists them": "previous_vectors",
             "The committed definition schema and its package copies are generated": "definition_schema",
             "Documentation builds without warnings": "doc", "Core builds for WebAssembly": "wasm_build",
             "Crate packages": "package"},
    "cli": {"Tests": "cli_test", "Crates package": "cli_package"},
    "mcp": {"Tests": "mcp_test", "Every tool result matches its output schema": "mcp_schemas"},
    "msrv": {"Core, CLI, C ABI and MCP server build, and the core passes conformance, on the minimum supported Rust version": "msrv"},
    "deny": {"Dependencies meet deny.toml": "deny"},
    "bench": {"The comparison passes and fails on recorded timings": "bench_compare",
              "Benchmarks, compared with the base, in the job summary": "bench"},
    "behaviour": {"The comparison works on made-up answers": "behaviour_self_test",
                  "Answers, compared with the base, in the job summary": "behaviour"},
    "python": {"Build and install the wheel": "py_wheel", "Tests": "py_tests",
               "Consumer-side type check of the installed package": "py_typecheck",
               "pandas accessor tests and type check": "py_pandas_tests",
               "pandas accessor tests with the oldest pandas the extra allows": "py_pandas_tests",
               "Arrow bulk path tests": "py_arrow_tests",
               "Arrow bulk path type check and benchmark, written to the job summary": "py_typecheck_arrow"},
    "js": {"Build": "js_build", "Tests": "js_tests",
           "Consumer-side type check under nodenext, bundler and node10": "js_typecheck"},
    "c": {"NULL, invalid UTF-8, panics and shared handles at the boundary": "c_test", "Build the libraries": "c_build",
          "C and C++ programs run, and the conformance cases replay from C": "c_suite",
          "The committed header is the one cbindgen generates": "c_header"},
    "dotnet": {"Build the native library": "dotnet_native", "Restore from the lock files": "dotnet_restore",
               "Tests, and the conformance cases replay": "dotnet_tests",
               "The same tests on the packed NuGet package": "dotnet_package_tests"},
    "fuzz": {"Formatting and Clippy": "fuzz_clippy"},
    # The jobs of go.yml, which ci.yml calls as "go / core" and "go / test (...)".
    "core": {"The package's levels, error codes and columns equal the core's": "py_binding_types",
             "Build the module": "go_module", "Translate it to Go": "go_core"},
    "test": {"Vet": "go_vet", "Tests, and the conformance cases replay": "go_test"},
    "consistency": {"Every package has the same version": "versions", "Every package README is present": "package_readmes",
                    "Every changelog fragment is well formed": "changelog",
                    "Every source file has a copyright line and an SPDX licence identifier": "headers",
                    "Only the C library uses unsafe code": "unsafe",
                    "Binding types match the core and the error catalogue in the spec": "py_binding_types"},
    "docs": {"Run DavidAnson/markdownlint-cli2-action": "markdownlint", "Run streetsidesoftware/cspell-action": "cspell",
             "yamllint": "yamllint", "Issue forms match GitHub's schema": "schema_issue_forms",
             "Issue template chooser matches GitHub's schema": "schema_issue_config",
             "Workflows match GitHub's schema": "schema_workflows", "Discussion forms match GitHub's schema": "schema_discussions",
             "Dependabot config matches GitHub's schema": "schema_dependabot",
             "Workflows pass the zizmor security audits": "zizmor",
             "Every file has copyright and licence information (REUSE)": "reuse",
             "Files that OpenSSF Scorecard reads keep their scores": "scores",
             "The published Scorecard and Best Practices results are not lower than the baseline": "scores_online",
             "check.py chooses the right commands for a change": "check_self_test",
             "The flaky test report and deflake work on made-up runs": "flaky_self_test",
             "The failure report, land and the package comparison work on made-up input": "pr_self_test",
             "The pull request bot works on made-up pull requests": "pr_bot_self_test",
             "Verification output matches the committed output": "verify_claims",
             "Conformance vectors match their generators": "generators",
             "pandas FY5253 vectors match their generator": "pandas_vectors",
             "Every vector's definition meets the definition schema, and structural errors fail it": "vectors_schema",
             "Evidence register is well formed": "quotes", "Evidence page matches the register": "render_evidence",
             "Links to files in the repository": "local_links",
             "Every external link in Markdown files": "lychee_md",
             "Every external link in the website's MDX pages": "lychee_mdx"},
    "lean": {"Every main theorem has a negative control that fits the model": "lean_controls_fit",
             "Check the proofs": "lean_proofs", "The main theorems use only the expected axioms": "lean_axioms",
             "Replay the proofs through the kernel": "lean_replay",
             "Build the model's side of the comparison": "lean_compare_build",
             "Compare the Rust core with the model": "lean_compare"},
    "site": {"Install": "site_install", "Build": "site_build", "Type-check": "site_check", "Tests": "site_tests",
             "Executable examples": "site_examples", "Internal links in the built site": "site_links"},
}

# What check.py has no step for. CI-001 is the first name. Codes are stable: add at the end.
CI_NAMES = ("other setup timeout rebuild transcripts semver coverage dbt fuzz licences vulnerabilities size_budget "
            "ci_passed kani mutants").split()
# CI steps that run two of check.py's commands.
BOTH = {"msrv": ("msrv", "msrv_conformance"), "fuzz_clippy": ("fuzz_fmt", "fuzz_clippy")}
SAME = "python -I scripts/check.py rust mcp python js c dotnet transcripts"
# A step name's start, and its CI name, kind, local command (or null for CI's own) and fix. The first match decides.
CI_STEPS = [
    (r"(The rebuilt .* identical|A rebuild from an empty)", "rebuild", "test", None,
     "Two builds of one commit differ, so the build is not reproducible. Compare the file named under differs in both builds."),
    (r"(Every binding on every platform returns|The MCP server gives the same bytes)", "transcripts", "test", SAME, None),
    (r"The public API change is compatible", "semver", "rule", "cargo semver-checks --package fiscalclock",
     "Keep the API compatible, or mark the title with ! if the break is intended (GOVERNANCE.md)."),
    (r"(Check line and region coverage|Report coverage)", "coverage", "rule", None, "If a test failed, correct that first. Otherwise add tests for the code that no test reaches."),
    (r"The package builds, and its table equals dimension", "dbt", "test", None, None),
    (r"Each target runs for 90 seconds", "fuzz", "test", "python -I scripts/check.py fuzz", None),
    (r"Licence copies in the packages match", "licences", "rule", None, "Copy LICENSE-MIT and LICENSE-APACHE from the top folder into the package."),
    (r"No new dependency has a known vulnerability", "vulnerabilities", "rule", "cargo deny --locked check",
     "Take a version without the vulnerability."),
    (r"The packed tarball and the \.wasm", "size_budget", "rule", None, None),
    (r"Every job that the change can affect passed", "ci_passed", "infrastructure", None, "Run it again: no job failed."),
    (r"Prove (every|the) harness", "kani", "proof", None, None),
    (r"Mutants in", "mutants", "test", "cargo mutants -p fiscalclock --cargo-arg=--locked --profile release", "Add a test that fails on the mutant."),
    (r"(Set up |Install |Start |Post |Initialize |Run \S+/\S+@)", "setup", "infrastructure", None,
     "Run the job again. If it fails twice, the tool or its pin is at fault."),
    (r"", "other", "test", None, None),
]
LOST = ("timeout", "infrastructure", None, "Run the job again. If it is cut off twice, it needs less work or more time.")


class Stop(Exception):
    """Why explain or land goes no further."""


def gh(*args, ok=True):
    """The GitHub CLI's output."""
    exe = shutil.which("gh")
    if exe is None:
        raise Stop("gh not found: install the GitHub CLI (https://cli.github.com) and run gh auth login")
    ran = subprocess.run([exe, *args], cwd=ROOT, capture_output=True, stdin=subprocess.DEVNULL)
    if ran.returncode and ok:
        raise Stop(f"gh {' '.join(args[:3])} failed: {ran.stderr.decode('utf-8', 'replace').strip()[:500]}")
    return ran.stdout.decode("utf-8", "replace") if ran.returncode == 0 else None


def api(path, *args):
    return json.loads(gh("api", f"repos/{REPO}/{path}", *args))


def pages(path, key=None):
    """Every item of a paged list."""
    found = json.loads(gh("api", "--paginate", "--slurp", f"repos/{REPO}/{path}{'&' if '?' in path else '?'}per_page=100"))
    return [item for page in found for item in (page[key] if key else page)]


# Reading a failed run.

def clean(line):
    """A log line without its time, its colours and this repository's path on the runner."""
    line = re.sub(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ", "", line)
    line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]", "", line)
    return re.sub(r"(/home/runner/work/|/Users/runner/work/|/?[A-Z]:[/\\]+a[/\\]+)(\w+)[/\\]+\2[/\\]+", "", line).replace("\\\\", "/")


def sections(log):
    """Each step's start time, command and output, for the steps that failed. GitHub
    writes the command in a group, and an error line where a step fails."""
    found, start, command, env, output, header = [], "", [], {}, [], False
    for raw in log.splitlines():
        line = clean(raw)
        if line.startswith("##[group]Run "):
            start, command, env, output, header = raw.lstrip("\ufeff")[:19], [], {}, [], True
        elif header and line.startswith("##[endgroup]"):
            header = False
        elif header:
            if "\x1b[36;1m" in raw:
                command.append(line)
            elif setting := re.fullmatch(r"  (\w+): (.+)", line):
                env[setting[1]] = setting[2]
        elif line.startswith("##[error]"):
            text = line.removeprefix("##[error]")
            if not text.startswith("Process completed with exit code"):
                output.append(f"error: {text}")
            # GitHub prints a masked secret as ***, so that name stays as it is.
            values = {name: value for name, value in env.items() if "***" not in value}
            found.append((start, [re.sub(r"\$\{?(\w+)\}?", lambda m: values.get(m[1], m[0]), part) for part in command], list(output)))
        elif not line.startswith(("##[group]", "##[endgroup]")):
            output.append(line)
    return found


def folder(job, step):
    """The working directory that the workflows give this step."""
    for path in sorted((ROOT / ".github/workflows").glob("*.yml")):
        for block in re.split(r"^  (?=[\w-]+:$)", path.read_text(encoding="utf-8"), flags=re.M):
            if block.startswith(f"{job}:") and f"- name: {step}\n" in block:
                return next(iter(re.findall(r"^        working-directory: (\S+)", block.split(f"- name: {step}\n")[1].split("\n      - ")[0], re.M)), "")
    return ""


def failures_of(job, log, repository, known=frozenset()):
    """The failed steps of one job in the report format. known has the flaky tests."""
    # "python (ubuntu-24.04, 3.14)", and "build / wheels (linux)" from a reusable workflow.
    short = job["name"].rsplit(" / ", 1)[-1].split(" (")[0]
    failed = [step for step in job["steps"] or [] if step["conclusion"] == "failure"]
    logs = sections(log)
    steps = {step.name: (group, step) for group, steps in check.GROUPS.items() for step in steps}
    found = []
    for step in failed:
        # A step's log starts in its first second. One without a log of its own gets the job's last lines.
        own = next((s for s in logs if step["started_at"][:19] <= s[0] <= (step["completed_at"] or "9")[:19]), None)
        if own:
            logs.remove(own)
        _, command, lines = own or ("", [], [clean(line) for line in log.splitlines()][-30:])
        name = next((ours for theirs, ours in STEPS.get(short, {}).items() if step["name"].split("@")[0] == theirs), None)
        if name:
            one = check.failure(*steps[name], lines, **repository)
            if name in BOTH:
                one["reproduce"] = "\n".join(check.command_text(steps[both][1]) for both in BOTH[name])
        else:
            _, name, kind, reproduce, fix = next(row for row in CI_STEPS if re.match(row[0], step["name"]))
            where = folder(short, step["name"])
            # An action's own command, and one that installs a tool on the runner, are no use on another computer.
            if not reproduce and command and name != "setup" and "/_actions/" not in command[0]:
                reproduce = "\n".join([*([f"cd {where}"] if where else []), *command])
            one = ci_failure(name, kind, reproduce, fix, lines, where, repository)
        if listed := sorted(f"{suite} {test}" for suite, test in set(flaky.failed_tests(lines)) & known):
            one["known_flaky"] = listed
        found.append({**one, "job": job["name"], "step": step["name"]})
    if not failed:
        name, kind, reproduce, fix = LOST
        lines = [clean(line) for line in log.splitlines()][-30:]
        found.append({**ci_failure(name, kind, reproduce, fix, lines, "", repository), "job": job["name"], "step": None})
    return found


def ci_failure(name, kind, reproduce, fix, lines, where, repository):
    differs = check.differing_file(lines)
    return {
        "code": f"CI-{CI_NAMES.index(name) + 1:03}", "job": None, "step": None, "kind": kind,
        "where": check.location(lines, where, repository["exists"]),
        **({"differs": differs} if differs else {}),
        "log": check.relevant(lines), "reproduce": reproduce, "fix": fix, "docs": "AGENTS.md#build-test-and-lint",
    }


def job_log(number, sleep=time.sleep):
    """A job's log, which GitHub can take a while to serve after the job ends."""
    # Logs have colour codes, which newer versions of gh print only when asked. clean() removes them.
    flag = "--allow-escape-sequences"
    flags = [flag] if flag in gh("api", "--help") else []
    for left in range(5, -1, -1):
        try:
            return gh("api", f"repos/{REPO}/actions/jobs/{number}/logs", *flags)
        except Stop as stop:
            print(stop, file=sys.stderr, flush=True)
            if left:
                sleep(10)
    return "error: GitHub did not serve this job's log"


def run_failures(run, repository, known=frozenset()):
    """Why one run failed."""
    jobs = pages(f"actions/runs/{run['id']}/jobs?filter=all", "jobs")
    latest = max((job["run_attempt"] for job in jobs), default=0)  # a run that has not started has none
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    # A job that ran out of time ends as cancelled, and so does one that a newer push stopped.
    bad = [job for job in jobs if job["run_attempt"] == latest and
           (job["conclusion"] in ("failure", "timed_out") or job["conclusion"] == "cancelled" and run["conclusion"] != "cancelled")]
    others = [job for job in bad if job["name"] != "ci-passed"]
    found = []
    for job in others or bad:
        log = job_log(job["id"])
        for one in failures_of(job, log, repository, known):
            # An earlier attempt of this run tested the same commit.
            if job["name"] in passed:
                one["kind"] = "flaky"
            # One mistake often fails several legs of a job at the same line.
            same = next((two for two in found if one["where"] and all(one[key] == two[key] for key in ("code", "step", "kind", "where"))), None)
            if same:
                same["job"] += f", {one['job']}"
                if listed := sorted({*same.get("known_flaky", ()), *one.get("known_flaky", ())}):
                    same["known_flaky"] = listed
            else:
                found.append(one)
    return found


def overlaps(number):
    """The other open pull requests that change the same files."""
    query = """query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) {
      pullRequests(states: OPEN, first: 100) { nodes { number files(first: 100) { nodes { path } } } } } }"""
    owner, name = REPO.split("/")
    found = json.loads(gh("api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}"))
    files = {pr["number"]: {file["path"] for file in pr["files"]["nodes"]} for pr in found["data"]["repository"]["pullRequests"]["nodes"]}
    mine = files.pop(number, set())
    return [{"pr": other, "files": sorted(mine & theirs)} for other, theirs in sorted(files.items()) if mine & theirs]


def fetch(number):
    """Fetches main, and the pull request if there is one, from this repository, and returns main's commit.

    A contributor's origin is often their fork, so this names no remote and changes no branch."""
    main = None
    for ref in ["main", *([f"pull/{number}/head"] if number else [])]:
        got = check.git("fetch", "--quiet", "--no-tags", f"https://github.com/{REPO}.git", ref)
        if got.returncode:
            raise Stop(f"git fetch of {ref} failed: {got.stderr.strip()[:500]}")
        main = main or check.git("rev-parse", "FETCH_HEAD").stdout.strip()
    return main


def build_report(runs, base, head, number):
    """The report for a commit's failed runs. base is main's commit; number is the pull request, or None."""
    names = subprocess.run(["git", "ls-tree", "-rz", "--name-only", head], cwd=ROOT, capture_output=True).stdout.decode().split("\0")
    repository = {"exists": set(names).__contains__, "read": lambda name: check.git("show", f"{head}:{name}").stdout}
    known = flaky.known_flaky(REPO, gh) if runs else set()
    failures = [one for run in runs for one in run_failures(run, repository, known)]
    return {**check.report(base, failures, head), "overlaps": overlaps(number) if number else []}


def behaviour(runs):
    """What the behaviour job of these runs found (scripts/behaviour.py), or None if it did not run."""
    for run in runs:
        with tempfile.TemporaryDirectory() as folder:
            got = gh("run", "download", str(run["id"]), "--repo", REPO, "--name", "behaviour", "--dir", folder, ok=False)
            if got is not None:
                return json.loads((Path(folder) / "behaviour.json").read_text(encoding="utf-8"))
    return None


def text(report):
    """The report as Markdown, for the job summary and the terminal."""
    lines = [f"head: `{report['head']}`", f"behind main: {report['behind_main']}",
             f"conflicts with main: {', '.join(report['conflicts'] or []) or 'none'}",
             "overlaps: " + ("; ".join(f"#{one['pr']} ({', '.join(one['files'])})" for one in report["overlaps"]) or "none"),
             f"failures: {len(report['failures'])}",
             *(f"{one['workflow']}: {one['state']}" for one in report.get("waiting", ()))]
    found = report.get("behaviour")
    if found:
        lines += [f"behaviour: {found['headline']}", *(f"  - {one['calendar']}, {one['when']}: {one['change']}" for one in found.get("examples", ()))]
    out = "\n".join(line if line.startswith("  - ") else f"- {line}" for line in lines) + "\n"
    for one in report["failures"]:
        out += f"\n### {one['code']} {one['job']}: {one['step'] or 'the whole job'}\n\n"
        for key in ("kind", "where", "theorem", "goal", "differs", "reproduce", "fix", "docs"):
            if value := one.get(key):
                out += f"- {key}: {value}\n" if "\n" not in value else f"- {key}:\n\n{fence(value)}\n"
        if listed := one.get("known_flaky"):
            names = ", ".join(flaky.code(name) for name in listed)
            out += f"- known flaky: {names}. Do not change code to make it pass unless your change is about it.\n"
        out += f"\n{fence(chr(10).join(one['log']))}"
    return out


def fence(value):
    """A code block that its content cannot close."""
    ticks = "`" * max(3, 1 + max(map(len, re.findall("`+", value)), default=0))
    return f"{ticks}text\n{value}\n{ticks}\n"


def latest_runs(head):
    """The latest run of each workflow on a commit."""
    latest = {}
    for run in sorted(pages(f"actions/runs?head_sha={head}", "workflow_runs"), key=lambda run: run["id"]):
        latest[run["workflow_id"]] = run
    return list(latest.values())


def unfinished(run):
    """What a run waits for, or None when it has finished."""
    if "action_required" in (run["status"], run["conclusion"]):
        return "waiting for the maintainer to approve the run; nothing is wrong with the change"
    if run["status"] == "completed":
        return None
    return "still running" if run["status"] == "in_progress" else "waiting to start"


def explain(number, as_json):
    head = api(f"pulls/{number}")["head"]["sha"]
    base = fetch(number)
    runs = latest_runs(head)
    report = build_report([run for run in runs if run["conclusion"] not in ("success", "skipped", "cancelled")], base, head, number)
    report["waiting"] = [{"workflow": run["name"], "state": state} for run in runs if (state := unfinished(run))]
    report["behaviour"] = behaviour([run for run in runs if run["name"] == "ci"])
    print(json.dumps(report, indent=2) if as_json else text(report))


def ci_report():
    """Writes report.json and the job summary for the run that this job is part of."""
    run = api(f"actions/runs/{os.environ['GITHUB_RUN_ID']}")
    match = re.fullmatch(r"refs/pull/(\d+)/merge", os.environ["GITHUB_REF"])
    number = int(match[1]) if match else None
    report = build_report([run], fetch(number), run["head_sha"], number)
    report["behaviour"] = behaviour([run])
    Path("report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(text(report))
    print(json.dumps(report, indent=2))


# Hints.

def hints(title, body, messages, changed):
    """What the author may want to correct. changed has the changed files that existed before, and those that are new."""
    before, new = changed
    found = []
    if not TITLE.fullmatch(title):
        found.append("The title becomes the commit message, so write it like 'fix: reject a week count of 0' or 'docs: correct a link'. "
                     "CONTRIBUTING.md lists the types. You can edit it now, or the maintainer will when merging.")
    elif re.match("feat|fix|perf", title) and not any(name.startswith("changelog.d/") for name in before + new):
        found.append("If users will notice this change, add a line about it in changelog.d/ (its README has an example). "
                     "If they will not, ignore this.")
    if any(name.startswith("conformance/vectors/") for name in before) and not re.search(r"#\d+|/issues/\d+", body):
        found.append("This changes or removes an existing vector. If an expected result changed, link the issue that explains why.")
    if any(re.search(r"^\W*(generated (with|by)|co-authored-by:)", text, re.I | re.M) for text in (body, *messages)):
        found.append("The description or a commit has a 'Co-authored-by' or 'Generated with' line. If it names a tool, "
                     "remove it from the description, and say what the tool did under 'AI assistance' instead.")
    return found


def show_hints(number):
    def names(diff_filter):
        return check.git("-c", "core.quotePath=off", "diff", "--no-renames", "--name-only", f"--diff-filter={diff_filter}",
                         "HEAD^1", "HEAD").stdout.splitlines()

    try:
        pr = api(f"pulls/{number}")
        messages = [commit["commit"]["message"] for commit in pages(f"pulls/{number}/commits")]
    except Stop as stop:
        return print(f"no hints: {stop}")
    for hint in hints(pr["title"], pr["body"] or "", messages, (names("a"), names("A"))):
        print(f"::warning title=A hint::{hint}")


# Landing.

TITLE = re.compile(r"(feat|fix|docs|test|ci|chore|refactor|perf)(\([\w./, -]+\))?!?: \S.*")
GOOD = {"success", "skipped", "neutral"}
WAIT, LIMIT = 60, 3 * 60  # seconds between looks, and the most looks


def owned(number, me):
    """The pull request, if it may be landed."""
    pr = api(f"pulls/{number}")
    problem = ("is not open" if pr["state"] != "open" else
               "is a draft" if pr["draft"] else
               f"was written by {pr['user']['login']}; land takes only your own" if pr["user"]["login"] != me else
               "does not target main" if pr["base"]["ref"] != "main" else
               "comes from a fork" if (pr["head"]["repo"] or {}).get("full_name") != REPO else
               "has a title that is not a Conventional Commit" if not TITLE.fullmatch(pr["title"]) else None)
    if problem:
        raise Stop(f"#{number} {problem}")
    return pr


def behind(sha):
    return api(f"compare/main...{sha}?per_page=1")["behind_by"]


def update(number, sha, sleep):
    """Merges main into the branch and returns the new head, once it is sure that nothing else was pushed."""
    if gh("api", "-X", "PUT", f"repos/{REPO}/pulls/{number}/update-branch", "-f", f"expected_head_sha={sha}", ok=False) is None:
        raise Stop(f"#{number} does not merge with main: resolve the conflict, push, and run land again")
    for _ in range(LIMIT):
        head = api(f"pulls/{number}")["head"]["sha"]
        if head != sha:
            parents = [parent["sha"] for parent in api(f"commits/{head}")["parents"]]
            if len(parents) != 2 or parents[0] != sha or api(f"compare/main...{parents[1]}?per_page=1")["ahead_by"]:
                raise Stop(f"#{number} got a commit that is not the merge of main: {head}")
            return head
        sleep(5)
    raise Stop(f"#{number} was not updated in time")


def wait_for_green(number, sha, sleep):
    """Returns once every check of this commit has passed. ci-passed and CodeQL must be among them."""
    for _ in range(LIMIT):
        if api(f"pulls/{number}")["head"]["sha"] != sha:
            raise Stop(f"#{number} got a new commit while its checks ran; run land again")
        every = sorted(pages(f"commits/{sha}/check-runs?filter=latest", "check_runs"), key=lambda run: run["id"])
        runs = {(run["app"]["slug"], run["name"]): run["conclusion"] for run in every}
        # A cancelled check counts as failed unless the same check ran again after it.
        bad = [run for run in every if run["conclusion"] and run["conclusion"] not in GOOD]
        red = [run["name"] for run in bad if run["conclusion"] != "cancelled" or runs[run["app"]["slug"], run["name"]] == "cancelled"]
        states = {status["context"]: status["state"] for status in api(f"commits/{sha}/status?per_page=100")["statuses"]}
        red += [name for name, state in states.items() if state in ("failure", "error")]
        # A workflow that has not started, or could not start, has no check runs.
        workflows = latest_runs(sha)
        red += [f"workflow {run['name']}" for run in workflows if run["status"] == "completed" and run["conclusion"] not in GOOD]
        if red:
            raise Stop(f"#{number} failed {', '.join(sorted(red))}. To see why: python -I scripts/pr.py explain {number}")
        waiting = [name for (_, name), result in runs.items() if not result] + [n for n, state in states.items() if state == "pending"]
        waiting += [f"workflow {run['name']}" for run in workflows if run["status"] != "completed"]
        needed = [("github-actions", "ci-passed"), ("github-advanced-security", "CodeQL")]
        if not waiting and all(runs.get(name) == "success" for name in needed):
            return
        sleep(WAIT)
    raise Stop(f"#{number} still has unfinished checks: {', '.join(waiting) or 'ci-passed or CodeQL did not report'}")


def open_threads(number):
    query = """query($owner: String!, $name: String!, $number: Int!) { repository(owner: $owner, name: $name) {
      pullRequest(number: $number) { reviewDecision reviewThreads(first: 100) { nodes { isResolved } } } } }"""
    owner, name = REPO.split("/")
    pr = json.loads(gh("api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}",
                       "-F", f"number={number}"))["data"]["repository"]["pullRequest"]
    if pr["reviewDecision"] == "CHANGES_REQUESTED":
        raise Stop(f"#{number} has a review that asks for changes")
    return sum(not thread["isResolved"] for thread in pr["reviewThreads"]["nodes"])


def land(numbers, without_approval=False, sleep=time.sleep):
    me = json.loads(gh("api", "user"))["login"]
    if me != REPO.split("/")[0]:
        raise Stop(f"land is for the maintainer, and gh is signed in as {me}")
    for number in numbers:
        sha = owned(number, me)["head"]["sha"]
        while True:
            if behind(sha):
                print(f"#{number}: merging main into the branch", flush=True)
                sha = update(number, sha, sleep)
            print(f"#{number}: waiting for the checks of {sha[:9]}", flush=True)
            wait_for_green(number, sha, sleep)
            if threads := open_threads(number):
                raise Stop(f"#{number} has {threads} unresolved review comments")
            if not behind(sha):  # main can move while the checks run
                break
        if owned(number, me)["head"]["sha"] != sha:
            raise Stop(f"#{number} got a new commit after its checks passed; run land again")
        # GitHub refuses the merge if the head is no longer this commit.
        merge = ["pr", "merge", str(number), "--repo", REPO, "--squash", "--match-head-commit", sha]
        if gh(*merge, *(["--admin"] if without_approval else []), ok=False) is None:
            raise Stop(f"#{number}: every check passed, but GitHub refused the merge. If only the approval of another person "
                       "is missing, --without-approval uses your right to merge without one")
        if not api(f"pulls/{number}")["merged"]:
            raise Stop(f"#{number} is not merged; look at it on GitHub")
        print(f"#{number}: merged", flush=True)


def self_test():
    # Every CI step named here exists, so renaming one there means renaming it here.
    workflows = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / ".github/workflows").glob("*.yml"))
    for job, steps in STEPS.items():
        assert f"\n  {job}:\n" in workflows, job
        for theirs, ours in steps.items():
            uses = theirs.removeprefix("Run ")
            assert f"- name: {theirs}\n" in workflows or f"uses: {uses}@" in workflows, theirs
            assert ours in check.CODE_OF, ours
    names = re.findall(r"- name: (.+)", workflows)
    for pattern, ours, *_ in CI_STEPS:
        assert ours in CI_NAMES and (ours in ("setup", "other") or any(re.match(pattern, name) for name in names)), pattern

    log = """\ufeff2026-01-01T00:00:01.0Z ##[group]Run cd formal
2026-01-01T00:00:01.0Z \x1b[36;1mlake build --wfail\x1b[0m
2026-01-01T00:00:01.0Z ##[endgroup]
2026-01-01T00:00:02.0Z trace: lean /home/runner/work/fiscalclock/fiscalclock/formal/FiscalModel/Weeks.lean
2026-01-01T00:00:02.0Z error: FiscalModel/Weeks.lean:4:2: unsolved goals
2026-01-01T00:00:02.0Z h : a < b
2026-01-01T00:00:02.0Z ⊢ a + 1 ≤
2026-01-01T00:00:02.0Z     b
2026-01-01T00:00:02.0Z error: FiscalModel/Weeks.lean:9:2: another
2026-01-01T00:00:03.0Z ##[error]Process completed with exit code 1.
2026-01-01T00:00:05.0Z ##[group]Run cmp a b
2026-01-01T00:00:05.0Z \x1b[36;1mpython -I scripts/same_files.py "$ONE" $TWO $HOME\x1b[0m
2026-01-01T00:00:05.0Z env:
2026-01-01T00:00:05.0Z   ONE: a.whl
2026-01-01T00:00:05.0Z   TWO: ***
2026-01-01T00:00:05.0Z ##[endgroup]
2026-01-01T00:00:06.0Z a.whl b.whl differ
2026-01-01T00:00:06.0Z first file that differs: fiscalclock/_core.pyd (byte 7; 9 and 9 bytes)
2026-01-01T00:00:06.0Z ##[error]Process completed with exit code 1."""
    lean = "import X\n\nprivate theorem week_fits (a b : Nat) : a < b := by\n  omega\n"
    repository = {"exists": {"formal/FiscalModel/Weeks.lean"}.__contains__, "read": lambda name: lean}

    def step(name, start, end, conclusion="failure"):
        return {"name": name, "conclusion": conclusion, "started_at": f"2026-01-01T00:00:0{start}Z", "completed_at": f"2026-01-01T00:00:0{end}Z"}

    def job(name, *steps, number=1, attempt=1, conclusion="failure"):
        return {"id": number, "name": name, "run_attempt": attempt, "conclusion": conclusion, "steps": list(steps)}

    proof, = failures_of(job("lean", step("Check the proofs", 1, 3)), log, repository)
    assert (proof["code"], proof["kind"], proof["where"]) == ("LEAN-001", "proof", "formal/FiscalModel/Weeks.lean:4"), proof
    assert (proof["theorem"], proof["goal"]) == ("week_fits", "⊢ a + 1 ≤\n    b"), proof
    assert proof["job"] == "lean" and proof["step"] == "Check the proofs" and len(proof["log"]) <= 30
    rebuild, = failures_of(job("build / wheels (linux, x)", step("The rebuilt wheels are identical, byte for byte", 5, 6)), log, repository)
    assert (rebuild["code"], rebuild["differs"]) == ("CI-004", "fiscalclock/_core.pyd"), rebuild
    assert rebuild["reproduce"] == 'python -I scripts/same_files.py "a.whl" $TWO $HOME', rebuild
    # build.yml's go job has no step in check.py; go.yml's jobs do.
    packaged, = failures_of(job("build / go", step("A rebuild from an empty target folder gives an identical package", 5, 6)), log, repository)
    assert (packaged["code"], packaged["differs"]) == ("CI-004", "fiscalclock/_core.pyd"), packaged
    replay, = failures_of(job("go / test (ubuntu-24.04, 1.27)", step("Tests, and the conformance cases replay", 5, 6)), log, repository)
    assert (replay["code"], replay["reproduce"]) == ("GO-004", "python -I scripts/check.py go"), replay
    setup, = failures_of(job("rust", step("Install Rust", 8, 9)), log, repository)
    assert (setup["code"], setup["kind"]) == ("CI-002", "infrastructure"), setup
    cut, = failures_of(job("fuzz", conclusion="cancelled"), log, repository)
    assert (cut["code"], cut["step"]) == ("CI-003", None), cut
    assert folder("lean", "Check the proofs") == "formal"
    assert clean("2026-01-01T00:00:01.0Z D:\\a\\fiscalclock\\fiscalclock\\x.py \x1b[1mhi") == "x.py hi"
    assert clean("location: 'D:\\\\a\\\\r\\\\r\\\\js\\\\a.js:9:1'") == "location: 'js/a.js:9:1'"
    ticked = fence("a ``` b ```` c")
    assert ticked.startswith("`````text\n") and ticked.endswith("\n`````\n")

    vector = ["conformance/vectors/cited/a.json"]
    assert hints("fix: x", "Closes #1", ["fix: x"], (vector, ["changelog.d/a.fixed.md"])) == []
    assert hints("docs: x", "", [], ([], vector)) == hints("ci: x", "", [], (["scripts/x.py"], [])) == []
    for arguments, start in [(("Update file", "", [], ([], [])), "The title"), (("feat(js)!: x", "", [], (["a"], [])), "If users"),
                             (("test: x", "no issue", [], (vector, [])), "This changes"),
                             (("ci: x", "", ["x\n\nCo-Authored-By: A <a@b.c>"], ([], [])), "The description"),
                             (("ci: x", "\U0001f916 Generated with [X](y)", [], ([], [])), "The description")]:
        hint, = hints(*arguments)
        assert hint.startswith(start), hint

    # A made-up GitHub: one answer per path, and a list of the changes asked for.
    global gh
    real, asked, state = gh, [], {}

    def fake(*args, ok=True):
        path = next((a for a in args if a.startswith(f"repos/{REPO}/")), "").removeprefix(f"repos/{REPO}/")
        if args == ("api", "--help"):
            return ""
        if args[:2] == ("api", "user"):
            return json.dumps({"login": state["me"]})
        if args[:2] == ("api", "graphql"):
            return json.dumps(state["graphql"])
        if "update-branch" in path or args[:2] == ("pr", "merge"):
            asked.append(args)
            return state["on_update" if "update-branch" in path else "on_merge"]()
        key = path.split("?")[0]
        if key.startswith("actions/jobs/"):
            return log
        answer = state[key]
        return json.dumps(answer() if callable(answer) else answer)

    try:
        gh = fake
        # An attempt that passed makes a failure flaky, and ci-passed is left out when another job failed.
        failed = step("Check the proofs", 1, 3)
        jobs = [job("lean", number=1, conclusion="success"), job("lean", failed, number=2, attempt=2),
                job("rust", failed, number=3, attempt=2), job("ci-passed", failed, number=4, attempt=2)]
        state["actions/runs/5/jobs"] = [{"jobs": jobs}]
        run = {"id": 5, "conclusion": "failure"}
        # A failed test that the tracking issue lists is marked, and the failure stays.
        test = ("rust", "tests/conformance.rs::every_conformance_vector_passes")
        output = "     Running tests/conformance.rs (x)\ntest every_conformance_vector_passes ... FAILED"
        tests = job("rust", step("Tests", 1, 3))
        marked, = failures_of(tests, log.replace("2026-01-01T00:00:02.0Z trace", output + "\ntrace"), repository, {test})
        assert marked["known_flaky"] == [f"rust {test[1]}"] and marked["kind"] == "test", marked
        assert "known flaky: `rust tests/" in text({"head": "x", "behind_main": 0, "conflicts": [], "overlaps": [],
                                                    "failures": [marked]})
        assert "known_flaky" not in failures_of(tests, log, repository, {test})[0]
        assert [(one["job"], one["kind"]) for one in run_failures(run, repository)] == [("lean", "flaky"), ("rust", "test")]
        state["actions/runs/5/jobs"] = [{"jobs": [job("lean", failed, number=n) for n in (1, 2)]}]
        assert [one["job"] for one in run_failures(run, repository)] == ["lean, lean"]
        state["actions/runs/5/jobs"] = [{"jobs": jobs[3:]}]
        assert [one["job"] for one in run_failures(run, repository)] == ["ci-passed"]
        # A run that waits for a slot or an approval has no jobs, and explain says what it waits for.
        state["actions/runs/5/jobs"] = [{"jobs": []}]
        assert run_failures({"id": 5, "conclusion": None}, repository) == []
        assert "approve" in unfinished({"status": "completed", "conclusion": "action_required"})
        assert unfinished({"status": "pending", "conclusion": None}) == "waiting to start"
        assert unfinished({"status": "in_progress", "conclusion": None}) == "still running"
        assert unfinished({"status": "completed", "conclusion": "failure"}) is None
        empty = {"head": "x", "behind_main": 0, "conflicts": [], "overlaps": [], "failures": []}
        assert "- ci: waiting to start" in text({**empty, "waiting": [{"workflow": "ci", "state": "waiting to start"}]})
        shown = text({**empty, "behaviour": {"headline": "7 of 9 answers changed", "examples": [
            {"calendar": "x.json", "when": "2028-01-30", "change": "week 52 became week 53"}]}})
        assert "- behaviour: 7 of 9 answers changed\n  - x.json, 2028-01-30: week 52 became week 53\n" in shown, shown
        files = {1: ["a", "b"], 2: ["b", "c"], 3: ["d"]}
        state["graphql"] = {"data": {"repository": {"pullRequests": {"nodes": [
            {"number": n, "files": {"nodes": [{"path": p} for p in paths]}} for n, paths in files.items()]}}}}
        assert overlaps(1) == [{"pr": 2, "files": ["b"]}]

        with contextlib.redirect_stdout(None):
            land_test(state, asked)
    finally:
        gh = real
    print("self-test passed")


def land_test(state, asked):
    owner = REPO.split("/")[0]

    def github(**changes):
        """A mergeable pull request, #7, one commit behind main."""
        asked.clear()
        state.clear()
        pr = {"state": "open", "draft": False, "merged": False, "title": "ci: x", "user": {"login": owner},
              "base": {"ref": "main"}, "head": {"sha": "old", "repo": {"full_name": REPO}}}
        check_run = {"id": 1, "app": {"slug": "github-actions"}, "name": "ci-passed", "conclusion": "success"}
        codeql = {"id": 2, "app": {"slug": "github-advanced-security"}, "name": "CodeQL", "conclusion": "success"}
        state.update({
            "me": owner, "pulls/7": pr, "compare/main...old": {"behind_by": 1}, "compare/main...new": {"behind_by": 0},
            "compare/main...main1": {"ahead_by": 0}, "commits/new": {"parents": [{"sha": "old"}, {"sha": "main1"}]},
            "commits/new/check-runs": [{"check_runs": [check_run, codeql]}], "commits/new/status": {"statuses": []},
            "actions/runs": [{"workflow_runs": [{"id": 1, "workflow_id": 1, "name": "ci", "status": "completed", "conclusion": "success"}]}],
            "graphql": {"data": {"repository": {"pullRequest": {"reviewDecision": None, "reviewThreads": {"nodes": []}}}}},
            "on_update": lambda: pr["head"].update(sha="new") or "{}", "on_merge": lambda: pr.update(merged=True) or "",
        })
        state.update(changes)
        return pr, check_run

    def outcome(slept=lambda seconds: None, **options):
        try:
            land([7], sleep=slept, **options)
            return "merged"
        except Stop as stop:
            assert not any(call[:2] == ("pr", "merge") for call in asked) or "refused" in str(stop), stop
            return str(stop)

    github()
    assert outcome() == "merged"
    assert asked[-1][-3:] == ("--squash", "--match-head-commit", "new") and "expected_head_sha=old" in asked[0], asked
    github()
    assert outcome(without_approval=True) == "merged" and asked[-1][-1] == "--admin"

    for change, why in [
        ({"state": "closed"}, "is not open"), ({"draft": True}, "draft"), ({"user": {"login": "someone"}}, "only your own"),
        ({"base": {"ref": "other"}}, "does not target main"), ({"title": "Update"}, "Conventional Commit"),
        ({"head": {"sha": "old", "repo": None}}, "fork"),
    ]:
        pr, _ = github()
        pr.update(change)
        assert why in outcome() and not asked, change
    github(me="someone")
    assert "for the maintainer" in outcome() and not asked
    github(on_update=lambda: None)
    assert "does not merge with main" in outcome()
    github(on_merge=lambda: None)
    assert "GitHub refused the merge" in outcome()
    github(**{"commits/new": {"parents": [{"sha": "old"}]}})  # somebody pushed instead
    assert "not the merge of main" in outcome()
    for conclusion in ("failure", "cancelled", "timed_out", "action_required"):
        _, ci = github()
        ci["conclusion"] = conclusion
        assert "failed ci-passed" in outcome(), conclusion
    # A check that was cancelled and ran again after that is judged by the later run.
    again = {"id": 0, "app": {"slug": "github-actions"}, "name": "ci-passed", "conclusion": "cancelled"}
    for first, want in ((again, "merged"), ({**again, "conclusion": "failure"}, "failed ci-passed")):
        github()
        state["commits/new/check-runs"][0]["check_runs"].append(first)
        assert want in outcome(), first
    github(**{"commits/new/status": {"statuses": [{"context": "review", "state": "failure"}]}})
    assert "failed review" in outcome()
    # Everything on the commit is green, but kani waits for a slot, or never started.
    kani = {"id": 2, "workflow_id": 2, "name": "kani", "status": "pending", "conclusion": None}
    for result, want in ((None, "unfinished checks: workflow kani"), ("startup_failure", "failed workflow kani"),
                         ("action_required", "failed workflow kani"), ("success", "merged")):
        github()
        state["actions/runs"][0]["workflow_runs"].append({**kani, "status": "completed" if result else "pending", "conclusion": result})
        assert want in outcome(), result
    github(**{"commits/new/check-runs": [{"check_runs": []}]})
    assert "did not report" in outcome()
    _, ci = github()
    ci["conclusion"] = None
    assert "unfinished checks: ci-passed" in outcome()
    # The checks finish while it waits, and then while it waits somebody pushes.
    _, ci = github()
    ci["conclusion"] = None
    assert outcome(slept=lambda seconds: ci.update(conclusion="success")) == "merged"
    pr, ci = github()
    ci["conclusion"] = None
    assert "new commit" in outcome(slept=lambda seconds: seconds == WAIT and pr["head"].update(sha="other"))
    # Main moves while the checks run: the branch is updated and tested again.
    behinds = iter([0, 1])
    github(**{"compare/main...old": {"behind_by": 1}, "compare/main...new": lambda: {"behind_by": next(behinds, 1)}})
    pr = state["pulls/7"]
    state["commits/new/check-runs"] = [{"check_runs": [dict(run) for run in state["commits/new/check-runs"][0]["check_runs"]]}]
    state["on_update"] = lambda: pr["head"].update(sha="new" if pr["head"]["sha"] == "old" else "newer") or "{}"
    state.update({"commits/newer": {"parents": [{"sha": "new"}, {"sha": "main1"}]}, "compare/main...newer": {"behind_by": 0},
                  "commits/newer/check-runs": state["commits/new/check-runs"], "commits/newer/status": {"statuses": []}})
    behinds = iter([1])
    assert outcome() == "merged" and asked[-1][-1] == "newer" and len(asked) == 3, asked
    for changes, why in [({"reviewDecision": "CHANGES_REQUESTED"}, "asks for changes"),
                         ({"reviewThreads": {"nodes": [{"isResolved": False}]}}, "1 unresolved")]:
        github()
        state["graphql"]["data"]["repository"]["pullRequest"].update(changes)
        assert why in outcome()


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--self-test", action="store_true", help="test this script with a made-up GitHub")
    commands = parser.add_subparsers(dest="command", metavar="command")
    one = commands.add_parser("explain", help="why a pull request's latest checks failed")
    one.add_argument("pr", type=int)
    one.add_argument("--json", action="store_true", help="print the report as JSON")
    many = commands.add_parser("land", help="for the maintainer: update, wait for green and squash-merge, one at a time")
    many.add_argument("prs", type=int, nargs="+", metavar="pr")
    many.add_argument("--without-approval", action="store_true",
                      help="use the maintainer's right to merge without another person's approval; every check must still pass")
    commands.add_parser("hints", help="for docs.yml: warnings about a pull request's text").add_argument("pr", type=int)
    commands.add_parser("report", help="for report.yml: write report.json and the job summary")
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
        elif args.command == "explain":
            explain(args.pr, args.json)
        elif args.command == "land":
            land(args.prs, args.without_approval)
        elif args.command == "hints":
            show_hints(args.pr)
        elif args.command == "report":
            ci_report()
        else:
            parser.print_help()
    except Stop as stop:
        sys.exit(f"stopped: {stop}")


if __name__ == "__main__":
    main()
