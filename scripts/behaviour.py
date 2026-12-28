# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Shows which answers a change to the core or a definition alters, by calendar and date.

``compare`` runs one driver (bench/examples/behaviour.rs) against the base commit
and against this checkout. For every definition in conformance/ and docs/examples/
it compares the year, quarter, period and week of each day from 1990 to 2060, the
bounds of each year, quarter and period, and the result of validation and of some
calls out of range. Labels, day numbers, other operations, and the wording of
messages and hints are not compared.

It writes to target/behaviour/: summary.md, behaviour.json (the ``behaviour``
section of the failure report) and changes.txt (every change). It fails when

- the answers for a calendar that the base has changed, unless the pull request
  links an issue and has a changelog fragment, as for a changed expected result;
- this checkout's driver does not build or run;
- the base's driver does not, which is "not comparable" and never "no change",
  unless the pull request links an issue and has a changelog fragment.

**The base is not proof of the right answer.** Published sources decide, so never
make an expected result from this output (AGENTS.md, "Correctness workflow").

``store`` writes this commit's answers to target/behaviour/stored.json. ci.yml
keeps main's in its cache, and ``compare`` uses them when they are of the exact
base commit, from the same driver, and have every definition it needs.
``show <file> <operation> <arguments>`` runs one call on a definition file or a
vector's definition, with the command-line interface.

Needs git and cargo, and in CI the GitHub CLI. Standard library only. Run with
``python -I scripts/behaviour.py compare [base]`` (default: origin/main), and
``--self-test`` to test it on made-up answers.
"""

import datetime
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # -I leaves the script's folder out
import changed_jobs
import changelog
import pr

OUT = ROOT / "target" / "behaviour"
STORED = OUT / "stored.json"
DRIVER = "bench/examples/behaviour.rs"
DAYS = (datetime.date(2061, 1, 1) - datetime.date(1990, 1, 1)).days
EXAMPLES, CALENDARS = 10, 40  # the most that the summary and the report list
DAY_FIELDS = ("year", "quarter", "period", "week")
PERIOD_FIELDS = ("start", "last day", "days", "weeks", "has an extra week")


class Failed(Exception):
    """A driver that did not build or run: args are what failed, and the end of its output."""


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def definitions(root):
    """Each definition file or vector in a checkout, with its definition on one line."""
    found = {}
    for line in (root / "conformance/cases.jsonl").read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        found[f"conformance/vectors/{case['id'].split('#')[0]}"] = case["definition"]
    for path in sorted((root / "docs/examples").glob("*.json")):
        value = json.loads(path.read_text(encoding="utf-8"))
        found[f"docs/examples/{path.name}"] = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return found


def answers(root, wanted):
    """The driver's block of answers for each wanted definition, from the core in root."""
    if root != ROOT:
        (root / DRIVER).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / DRIVER, root / DRIVER)
    # Cargo names a workspace's build files by their path inside it, so in one
    # folder it takes the build of one version for the other's.
    target = ROOT / "target" if root == ROOT else OUT / "base-target"
    if root != ROOT:
        shutil.rmtree(target, ignore_errors=True)
    build = ["cargo", "build", "--release", "--locked", "-p", "fiscalclock-bench", "--example", "behaviour",
             "--manifest-path", str(root / "Cargo.toml"), "--target-dir", str(target)]
    ran = subprocess.run(build, cwd=root, env={**os.environ, "CARGO_BUILD_BUILD_DIR": str(target)}, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    if ran.returncode:
        raise Failed("did not build", ran.stderr[-3000:])
    exe = target / "release/examples" / ("behaviour.exe" if os.name == "nt" else "behaviour")
    ran = subprocess.run([exe], input="\n".join([*wanted, ""]).encode(), capture_output=True)
    built_in, *blocks = re.split(r"^#\n", ran.stdout.decode("utf-8", "replace"), flags=re.M)
    if ran.returncode or len(blocks) != len(wanted):
        raise Failed("did not run to the end", ran.stderr.decode("utf-8", "replace")[-3000:])
    if Path(built_in.strip()) != root / "bench":
        raise Failed("is a build of another version", f"built in {built_in.strip()}, not in {root / 'bench'}")
    return dict(zip(wanted, blocks))


def driver_hash():
    return hashlib.sha256((ROOT / DRIVER).read_bytes()).hexdigest()


def stored(commit, wanted):
    """The stored answers, if they are this commit's and complete, or None."""
    try:
        data = json.loads(STORED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    usable = data["commit"] == commit and data["driver"] == driver_hash() and set(wanted) <= set(data["answers"])
    return data["answers"] if usable else None


# Comparing two blocks.

def parse(block):
    """A block as {day number: answer}, {(level, year, index): answer} and {call: answer}."""
    days, periods, calls = {}, {}, {}
    for line in block.splitlines():
        kind, rest = line.split(" ", 1)
        if kind == "days":
            first, last, answer = rest.split(" ", 2)
            days.update(dict.fromkeys(range(number(first), number(last) + 1), answer))
        elif kind == "period":
            level, year, index, answer = rest.split(" ", 3)
            periods[level, year, index] = answer
        else:
            op, args, answer = rest.split(" ", 2)
            calls[op, args] = answer
    return days, periods, calls


def number(text):
    return datetime.date.fromisoformat(text).toordinal()


def day(n):
    return datetime.date.fromordinal(n).isoformat()


def count(block):
    """How many answers a block has: one per day, period and call."""
    lines = [line.split(" ", 1)[0] for line in block.splitlines()]
    return len(lines) - lines.count("days") + (DAYS if "days" in lines else 0)


def say(answer, names):
    if answer.startswith("{"):
        value = json.loads(answer)
        if errors := value.get("errors"):
            text = "error " + ", ".join(f"{e['code']} at {e['path'] or 'the arguments'}" for e in errors[:3])
            return text + (f" and {len(errors) - 3} more" if len(errors) > 3 else "")
        return "valid" if value.get("ok") else ", ".join(f"{key} {value[key]}" for key in value if not isinstance(value[key], dict))
    return ", ".join(f"{name} {part}" for name, part in zip(names, answer.split(" ")))


@functools.lru_cache(maxsize=None)
def change(old, new, names):
    """What changed between two answers, such as "week 52 became week 53"."""
    if not old.startswith("{") and not new.startswith("{"):
        return ", ".join(f"{name} {a} became {name} {b}" for name, a, b in zip(names, old.split(" "), new.split(" ")) if a != b)
    before, after = say(old, names), say(new, names)
    if before != after:
        return f"{before} became {after}"
    at = next((n for n, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
    part = slice(max(0, at - 40), at + 60)
    return f"{before}: ...{old[part]}... became ...{new[part]}..."


def changes(old, new):
    """The changes between two blocks. Neighbouring days with the same change are one."""
    (days, periods, calls), (new_days, new_periods, new_calls) = parse(old), parse(new)
    found = []

    def add(kind, when, year, size, before, after, text, op, args):
        found.append({"kind": kind, "when": when, "year": year, "answers": size, "old": before, "new": after,
                      "change": text, "op": op, "args": args})

    for (op, args), answer in calls.items():
        after = new_calls.get((op, args))
        if after is None or after == answer:
            continue  # only a valid definition has calls, and `validate` shows that it is no longer one
        lost = count(old if days else new) - 1 if bool(days) != bool(new_days) else 0
        add("error", f"`{op}` `{args}`", None, 1 + lost, say(answer, DAY_FIELDS), say(after, DAY_FIELDS),
            change(answer, after, DAY_FIELDS), op, args)
    last = None
    for n, answer in days.items() if new_days else ():
        after = new_days[n]
        if after == answer:
            continue
        text = change(answer, after, DAY_FIELDS)
        year = day(n)[:4]
        if last == n - 1 and (found[-1]["change"], found[-1]["year"]) == (text, year):
            found[-1]["answers"] += 1
        else:
            add("days", day(n), year, 1, say(answer, DAY_FIELDS), say(after, DAY_FIELDS), text, "locate", f'{{"date":"{day(n)}"}}')
        last = n
    for one in found:
        if one["kind"] == "days" and one["answers"] > 1:
            one["when"] += f" to {day(number(one['when']) + one['answers'] - 1)}"
    # A period that only one side has is not listed: the days in it are.
    for (level, year, index), answer in periods.items():
        after = new_periods.get((level, year, index))
        if after is None or after == answer:
            continue
        name = f"year {year}" if level == "year" else f"{level} {index} of year {year}"
        when = answer[:4] if answer[:4].isdigit() else year
        add("period", name, when, 1, say(answer, PERIOD_FIELDS), say(after, PERIOD_FIELDS), change(answer, after, PERIOD_FIELDS),
            "period", f'{{"level":"{level}","year":{year},"index":{index}}}')
    return found


def compare(before, after, old, new):
    """The report on two versions. before and after are the two sets of definition
    files; old and new give each side's answers for every definition in either."""
    pairs, added = {}, {}
    for name, definition in before.items():
        # The same definition on both sides, even if the change removes or edits the file.
        pairs.setdefault((definition, definition), []).append(name)
        if after.get(name, definition) != definition:
            pairs.setdefault((definition, after[name]), []).append(f"{name} (edited)")
    for name, definition in after.items():
        if name not in before and (definition, definition) not in pairs:
            added.setdefault((definition, definition), []).append(name)

    def rows(some):
        for (a, b), names in some.items():
            found = changes(old[a], new[b]) if old[a] != new[b] else []
            yield {"calendar": names[0], "same_definition": names[1:], "answers": count(old[a]),
                   "changed": sum(one["answers"] for one in found), "changes": found}

    existing = list(rows(pairs))
    return {"checked": sum(row["answers"] for row in existing), "changed": sum(row["changed"] for row in existing),
            "calendars": existing, "added": list(rows(added)), "removed": sorted(set(before) - set(after))}


# Reporting.

def smallest(rows):
    """The smallest changes: first one of each kind from each calendar, then the next."""
    ranked = []
    for row in rows:
        seen = Counter()
        for one in sorted(row["changes"], key=lambda one: one["answers"]):
            ranked.append((seen[one["kind"]], one["answers"], len(ranked), {"calendar": row["calendar"], **one}))
            seen[one["kind"]] += 1
    return [{**one, "reproduce": f"python -I scripts/behaviour.py show {one['calendar'].removesuffix(' (edited)')} {one['op']} '{one['args']}'"}
            for *_, one in sorted(ranked, key=lambda item: item[:3])[:EXAMPLES]]


def years(row):
    """A row's changed answers by year; the year of a call without one is null."""
    found = Counter()
    for one in row["changes"]:
        found[one["year"]] += one["answers"]
    return dict(sorted(found.items(), key=lambda item: item[0] or ""))


def section(result):
    """The result without the unchanged calendars, for the summary and the failure report."""
    def brief(rows):
        rows = sorted((row for row in rows if row["changed"]), key=lambda row: -row["changed"])
        return [{"calendar": row["calendar"], "same_definition": len(row["same_definition"]), "changed": row["changed"],
                 "years": years(row)} for row in rows]

    changed, added = brief(result["calendars"]), brief(result["added"])
    return {
        "status": "changed" if changed else "same",
        "headline": f"{result['changed']:,} of {result['checked']:,} answers changed, in {len(changed)} of {len(result['calendars'])} calendars",
        "calendars": changed[:CALENDARS], "more_calendars": len(changed[CALENDARS:]),
        "examples": smallest(result["calendars"]),
        "added": [row["calendar"] for row in result["added"]][:CALENDARS], "more_added": len(result["added"][CALENDARS:]),
        "added_answers": sum(row["answers"] for row in result["added"]),
        "added_that_base_answers_differently": added[:CALENDARS], "added_examples": smallest(result["added"]),
        "removed": result["removed"][:CALENDARS],
    }


def incomparable(side, failed, files):
    return {"status": "not comparable", "headline": f"Not comparable: {side}'s driver {failed.args[0]}, so nothing is known about the answers",
            "output": failed.args[1].splitlines()[-30:], "changed_files": files}


def markdown(report):
    lines = ["### Behaviour, compared with the base", "", f"**{report['headline']}.**", ""]
    if report["status"] == "not comparable":
        lines += ["What changed:", "", *(f"- `{name}`" for name in report["changed_files"]), "", pr.fence("\n".join(report["output"]))]
        return "\n".join(lines)

    def table(rows):
        if not rows:
            return []
        text = ["| Calendar | Answers changed | By year |", "| --- | ---: | --- |"]
        for row in rows:
            same = f" and {row['same_definition']} with the same definition" if row["same_definition"] else ""
            when = ", ".join(f"{year or 'no year'}: {n:,}" for year, n in row["years"].items())
            text.append(f"| `{row['calendar']}`{same} | {row['changed']:,} | {when} |")
        return [*text, ""]

    def examples(some):
        for one in some:
            yield f"- `{one['calendar']}`, {one['when']}: {one['change']}"
            yield f"  - old: {one['old']}"
            yield f"  - new: {one['new']}"
            yield f"  - `{one['reproduce']}`"

    lines += table(report["calendars"])
    if report["more_calendars"]:
        lines += [f"And {report['more_calendars']} more calendars, in the artifact.", ""]
    if report["examples"]:
        lines += ["The smallest changes. Run a command on the base and on this branch to see both answers.", "", *examples(report["examples"]), ""]
    if report["added"]:
        lines += [f"New calendars, which are not changes ({report['added_answers']:,} answers by the base's version):", "",
                  *(f"- `{name}`" for name in report["added"])]
        lines += [f"- and {report['more_added']} more", ""] if report["more_added"] else [""]
    if report["added_that_base_answers_differently"]:
        lines += ["The base answers these new calendars differently:", "", *table(report["added_that_base_answers_differently"]),
                  *examples(report["added_examples"]), ""]
    if report["removed"]:
        lines += ["Files removed (their calendars were still compared):", "", *(f"- `{name}`" for name in report["removed"]), ""]
    if report["status"] == "changed":
        lines += ["The base is not proof of the right answer: published sources decide.", ""]
    return "\n".join(lines)


def missing(base, request):
    """What a pull request that changes answers still needs. request is its number, or None outside CI."""
    found = []
    names = changed_jobs.changed(base) or []
    if not any(name.startswith("changelog.d/") and changelog.NAME.match(Path(name).name) and (ROOT / name).is_file() for name in names):
        found.append("add a changelog fragment (changelog.d/README.md)")
    if request is None:
        print("Not a pull request, so nothing checked that it links an issue.")
        return found
    try:
        if not links_issue(pr.api(f"pulls/{request}")["body"] or ""):
            found.append("link the issue that explains the change in the description, then run this job again")
    except pr.Stop as stop:
        found.append(f"run this job again, because it could not read the description: {stop}")
    return found


def links_issue(body):
    """Whether the text links an issue of this repository. A pull request is not one."""
    for one in dict.fromkeys(re.findall(rf"(?:(?<![\w/&])#|github\.com/{re.escape(pr.REPO)}/issues/)(\d+)\b", body)):
        got = pr.gh("api", f"repos/{pr.REPO}/issues/{one}", ok=False)
        if got and "pull_request" not in json.loads(got):
            return True
    return False


def run_compare(base):
    base = git("merge-base", base, "HEAD")
    tree = OUT / "base"
    subprocess.run(["git", "worktree", "remove", "--force", str(tree)], cwd=ROOT, capture_output=True)  # one that a stopped run left
    git("worktree", "add", "--detach", "--force", str(tree), base)
    try:
        before, after = definitions(tree), definitions(ROOT)
        wanted = list(dict.fromkeys([*before.values(), *after.values()]))
        side = "this change"
        try:
            new = answers(ROOT, wanted)
            side = "the base"
            old = stored(base, wanted)
            print(f"Base {base}: {'stored answers' if old else 'built here'}", flush=True)
            result = compare(before, after, old or answers(tree, wanted), new)
            report = section(result)
        except Failed as failed:
            files = [name for name in changed_jobs.changed(base) or [] if "behaviour" in changed_jobs.jobs_for([name])]
            result, report = {"calendars": [], "added": []}, incomparable(side, failed, files)
    finally:
        git("worktree", "remove", "--force", str(tree))
    with open(OUT / "changes.txt", "w", encoding="utf-8", newline="\n") as out:
        for row in [*result["calendars"], *result["added"]]:
            for one in row["changes"]:
                print(f"{row['calendar']}: {one['when']}: {one['change']}", file=out)
    report["needs"] = missing(base, os.environ.get("NUMBER") or None) if report["status"] != "same" else []
    if report["status"] == "not comparable" and side == "this change":
        report["needs"] = [f"correct {DRIVER} or the core, so that the driver builds and runs"]
    text = markdown(report)
    (OUT / "behaviour.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (OUT / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    for need in report["needs"]:
        print(f"error: {report['headline']}. To pass: {need}")
    if report["status"] != "same" and not report["needs"]:
        print(f"::warning::{report['headline']}. The pull request links an issue and has a changelog fragment, so this passes.")
    return int(bool(report["needs"]))


def run_store():
    wanted = list(dict.fromkeys(definitions(ROOT).values()))
    data = {"commit": git("rev-parse", "HEAD"), "driver": driver_hash(), "answers": answers(ROOT, wanted)}
    STORED.write_text(json.dumps(data), encoding="utf-8")
    print(f"{sum(map(count, data['answers'].values())):,} answers for {len(wanted)} definitions of {data['commit']}")


def show(name, op, args):
    exe = ["cargo", "run", "--quiet", "--release", "--locked", "-p", "fiscalclock-cli", "--", op, "--definition", "-", "--args", args]
    return subprocess.run(exe, cwd=ROOT, input=definitions(ROOT)[name].encode()).returncode


def self_test():
    def block(weeks, end="2028-01-29", bad="NO", extra=""):
        lines = ["call validate {} {\"ok\":true}", f'call locate {{"date":"0001-01-01"}} {{"errors":[{{"code":"{bad}","path":"date","details":null}}]}}',
                 *(f"days {first} {last} {answer}" for first, last, answer in weeks), f"period year 2027 null 2027-01-31 {end} 364 52 false"]
        return "\n".join(lines) + f"\n{extra}"

    a = [("2028-01-23", "2028-01-29", "2027 4 12 52"), ("2028-01-30", "2028-02-05", "2028 1 1 1"), ("2028-02-06", "2028-02-12", "2028 1 1 2")]
    b = [a[0], ("2028-01-30", "2028-02-05", "2027 4 12 53"), ("2028-02-06", "2028-02-12", "2028 1 1 1")]
    invalid = 'call validate {} {"errors":[{"code":"BAD","path":"year","details":[1,2]}]}\n'
    assert changes(block(a), block(a)) == [] and count(block(a)) == DAYS + 3 and count(invalid) == 1
    # A 53-week year: the runs of days, and then the bounds.
    first, second, year = changes(block(a), block(b, "2028-02-05"))
    assert (first["when"], first["answers"]) == ("2028-01-30 to 2028-02-05", 7), first
    assert first["change"] == "year 2028 became year 2027, quarter 1 became quarter 4, period 1 became period 12, week 1 became week 53", first
    assert (second["when"], second["change"]) == ("2028-02-06 to 2028-02-12", "week 2 became week 1"), second
    assert (year["when"], year["change"], year["year"]) == ("year 2027", "last day 2028-01-29 became last day 2028-02-05", "2027"), year
    # Neighbouring weeks with the same change are one line.
    moved = [(first, last, answer.replace("2028 1 1", "2028 1 2")) for first, last, answer in a]
    one, = changes(block(a), block(moved))
    assert (one["when"], one["change"]) == ("2028-01-30 to 2028-02-12", "period 1 became period 2"), one
    # Errors: another code, other details, and a definition that is no longer valid.
    one, = changes(block(a), block(a, bad="YES"))
    assert one["change"] == "error NO at date became error YES at date" and one["year"] is None, one
    one, = changes(invalid, invalid.replace("[1,2]", "[0,1,2]"))
    assert "[1,2]" in one["change"] and "[0,1,2]" in one["change"], one
    for sides in ((block(a), invalid), (invalid, block(a))):
        one, = changes(*sides)
        assert one["answers"] == DAYS + 3 and "error BAD at year" in one["change"], one

    # A new calendar is an addition; an edited or a removed file does not hide a change.
    old, new = {"A": block(a), "B": block(a), "C": block(b)}, {"A": block(b), "B": block(b), "C": block(b)}
    alike = {"A": old["A"], "B": old["B"], "C": old["C"]}
    assert section(compare({"x": "A"}, {"x": "A"}, old, alike))["status"] == "same"
    result = section(compare({"x": "A"}, {"x": "A", "y": "B"}, old, {**new, "A": old["A"]}))
    assert result["status"] == "same" and result["added"] == ["y"] and result["added_that_base_answers_differently"], result
    assert section(compare({"x": "A"}, {}, old, new))["status"] == "changed"
    result = section(compare({"x": "A", "z": "A"}, {"x": "C", "z": "A"}, old, alike))
    assert [row["calendar"] for row in result["calendars"]] == ["x (edited)"], result
    result = section(compare({"x": "A", "z": "A"}, {"x": "A", "z": "A"}, old, new))
    assert result["headline"] == f"14 of {DAYS + 3:,} answers changed, in 1 of 1 calendars", result["headline"]
    assert result["calendars"] == [{"calendar": "x", "same_definition": 1, "changed": 14, "years": {"2028": 14}}], result
    text = markdown(result)
    assert "| `x` and 1 with the same definition | 14 | 2028: 14 |" in text and "show x locate '{\"date\":\"2028-01-30\"}'" in text, text
    # What cannot be compared never reads like no change.
    report = incomparable("the base", Failed("did not build", "error[E0599]"), ["crates/core/src/json.rs"])
    text = markdown(report)
    assert report["status"] == "not comparable" and "crates/core/src/json.rs" in text and "0 of" not in text, text

    # Only an issue of this repository counts as one.
    known, real = {"5": {}, "6": {"pull_request": {}}}, pr.gh
    try:
        pr.gh = lambda *args, ok: json.dumps(known[n]) if (n := args[1].rsplit("/", 1)[1]) in known else None
        for body, want in (("Closes #5", True), (f"https://github.com/{pr.REPO}/issues/5", True), ("#6 and #7", False), ("Closes #", False),
                           ("other/repo#5", False), ("https://github.com/a/b/issues/5", False), ("#7, #5", True)):
            assert links_issue(body) == want, body
    finally:
        pr.gh = real

    # Stored answers are used only for their own commit and driver, and when complete.
    global STORED
    kept = STORED
    try:
        STORED = OUT / "self-test.json"
        data = {"commit": "c", "driver": driver_hash(), "answers": {"A": "1"}}
        for text, commit, wanted, want in ((json.dumps(data), "c", ["A"], {"A": "1"}), (json.dumps(data), "d", ["A"], None),
                                           (json.dumps(data), "c", ["A", "B"], None), ("{", "c", [], None),
                                           (json.dumps({**data, "driver": "x"}), "c", ["A"], None)):
            STORED.write_text(text, encoding="utf-8")
            assert stored(commit, wanted) == want, (text, commit, wanted)
        STORED.unlink()
        assert stored("c", []) is None
    finally:
        STORED = kept
    assert len(definitions(ROOT)) > 100
    print("self-test passed")


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    OUT.mkdir(parents=True, exist_ok=True)
    command, *rest = sys.argv[1:] or [""]
    if command == "--self-test":
        self_test()
    elif command == "compare" and len(rest) < 2:
        return run_compare(*rest or ["origin/main"])
    elif command == "store" and not rest:
        run_store()
    elif command == "show" and len(rest) == 3:
        return show(*rest)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
