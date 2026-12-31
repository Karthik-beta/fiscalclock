# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The bot that comments on contributors' pull requests, for pr-bot.yml.

- ``checks`` keeps one comment on an open pull request up to date: why its checks
  failed, how to correct and reproduce each failure, and the hints of pr.py. It
  writes nothing on a pull request that never had a problem.
- ``thanks`` thanks a contributor on their first merged pull request, mentions the
  star button there if they have not starred the repository, and promotes them on
  their 3rd, 10th and 25th.
- ``self-check`` fails while the author has not said that they read their own change
  (the self-check workflow). Everything it asks for is in the description.

``--preview`` with a pull request or commit prints the comment and posts nothing.
Log lines, file names, and job and step names come from the pull request, so every
one of them is quoted: none can mention a person, add a link or end its code block.
Nothing from the pull request is checked out or run.

Needs git and the GitHub CLI. Standard library only. ``--self-test`` tests it with
a made-up GitHub.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script's folder out
import flaky
import pr

MARKER = "<!-- pr-bot {} -->"
FAILED = ("failure", "timed_out", "startup_failure")
SHOWN = 5  # failures described in full
GUIDE = f"https://github.com/{pr.REPO}/blob/main/CONTRIBUTING.md"

# The pull request's number picks the line, so neighbours differ. A fact in a joke must be true.
STAR_LINES = (
    "Closing entry: one {star} remains unreconciled. The auditors have agreed to look the other way.",
    "We ran the numbers. Contributions: 1. Stars: 0. The books would balance with one {star}.",
    "Some fiscal years have a 53rd week. This repository has room for one more {star}.",
    "Your {star} is not overdue. It has merely been deferred to a later period.",
    "`AMBIGUOUS_LABEL`: you clearly like this project, yet no {star} was found. Candidates: forgot, busy, saving it for Q4.",
    "This bot can explain a failed check, but it cannot press the {star} button. It has no hands. You see the problem.",
    "A {star} is a half-open interval: it has a start and, we hope, no end.",
    "Depreciation schedule for one {star}: none. They hold their value.",
    "Proposed accrual: one {star}, recognised in the period in which the pull request was merged.",
    "Forecast for the rest of the quarter: cloudy, with a chance of one {star}.",
    "Astronomers find new stars with telescopes. We just read the list, and yours is not on it yet: {star}.",
    "Immaterial disclosure: one {star} is missing from the notes to the accounts.",
    "If a pull request is merged and nobody presses {star}, did the quarter really close?",
    "Week 53 comes back every few years. This reminder never does: {star}.",
    "The bot asked for a raise. It was told to ask for a {star} instead.",
    "Price of one {star}: 0.00. Payment terms: net whenever.",
    "This library has no concept of holidays, so the {star} button is open today.",
    "Roses are red, a quarter is thirteen weeks (sometimes fourteen), poetry is hard, {star}?",
    "Internal audit found one irregularity: excellent work, no {star}.",
    "This library never reads the clock, by design. If it did, it would be {star} o'clock.",
    "Knock knock. Who's there? Week 53. Week 53 who? Exactly, everybody forgets it. Like the {star} button.",
    "`TIMESTAMP_REJECTED`: \"I'll do it later\" is not a civil date. {star}",
    "Your code passed every check. Your {star} did not report a status.",
    "Assets: one merged pull request. Liabilities: one {star}. Equity: our lasting respect, either way.",
)


# The template's line that only a person deletes.
SEAL = "**Unaudited.**"
ALMOST = ("**The books are open, and one signature is missing: yours.** Only a person can do this part, and it takes a few minutes. "
          "Edit the description of the pull request; no new commit is needed.")
RANKS = {3: "Auditor", 10: "Senior Auditor", 25: "Partner"}


def section(body, heading):
    """What somebody wrote under a heading of the template, without the template's own comments."""
    text = re.sub(r"<!--.*?(-->|\Z)", "", body, flags=re.S)
    found = re.search(rf"^## *{heading}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    return found[1].strip() if found else ""


def unchecked(body):
    """What the author still has to do themselves. It asks for little on purpose: CI checks the rest."""
    todo = []
    if SEAL in body:
        todo.append("**Read your own diff** from top to bottom, then delete the line that says *Unaudited*.")
    if len(section(body, "What I checked myself")) < 15:
        todo.append("**Say what you checked**, under a heading `## What I checked myself`: what you opened or ran, and what you saw. "
                    "One honest sentence in your own words is enough, in any language.")
    if not section(body, "AI assistance"):
        todo.append("**Say what an AI tool did**, under a heading `## AI assistance`, or write \"None\". AI help is welcome.")
    return todo


def self_check():
    """The self-check workflow: fails while the author has something left to do."""
    todo = unchecked(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["pull_request"]["body"] or "")
    text = "Nothing is left to sign. Thank you.\n"
    if todo:
        text = f"{ALMOST}\n\n" + "".join(f"- {one}\n" for one in todo)
    print(text)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(text)
    return bool(todo)


def bot_comment(number, kind):
    """The bot's own comment of a kind, or None. Anybody can write the marker, so the author counts too."""
    return next((one for one in pr.pages(f"issues/{number}/comments")
                 if one["user"]["login"] == flaky.AUTHOR and one["body"].startswith(MARKER.format(kind))), None)


def quoted(value, limit):
    """A code block with the start of each line."""
    return pr.fence("\n".join(line[:200] for line in value.splitlines())[:limit])


def failure_text(one):
    out = f"\n### {flaky.code(one['job'])}: {flaky.code(one['step'] or 'the whole job')}\n\n"
    if one["kind"] == "flaky" or one.get("known_flaky"):
        out += "This looks like a flaky test, not your change. You need not do anything about it.\n\n"
    if one["where"]:
        out += f"Where: {flaky.code(one['where'])}\n\n"
    if one["fix"]:
        # The fix for a tool that is not installed is a line of the log (check.missing_tool).
        out += f"{flaky.code(one['fix']) if one['kind'] == 'infrastructure' else one['fix']}\n\n"
    if one["reproduce"]:
        out += f"To see it on your computer:\n\n{quoted(one['reproduce'], 1000)}\n"
    return out + f"<details><summary>Log</summary>\n\n{quoted(chr(10).join(one['log']), 6000)}\n</details>\n"


def checks_text(head, report, waiting, hints, todo, had_comment):
    """The comment, or None when there is nothing to say."""
    failures, conflicts = report["failures"], report["conflicts"]
    if not (failures or conflicts or hints or todo or had_comment):
        return None
    running = f" Still to finish: {', '.join(map(flaky.code, waiting))}." if waiting else ""
    if failures:
        out = (f"**{len(failures)} failed {'step' if len(failures) == 1 else 'steps'}** on `{head[:9]}`.{running} "
               "Push a fix to the same branch: the checks run again, and this comment updates itself.\n")
    elif waiting:
        out = f"**Nothing has failed so far** on `{head[:9]}`.{running}\n"
    else:
        out = f"**Every check passed** on `{head[:9]}`. The next step is a person's review.\n"
    if conflicts:
        out += f"\nThe branch conflicts with `main` in {', '.join(map(flaky.code, conflicts[:10]))}. Merge `main` into it to resolve this.\n"
    out += "".join(map(failure_text, failures[:SHOWN]))
    if len(failures) > SHOWN:
        out += f"\n{len(failures) - SHOWN} more are in the summaries of the failed runs.\n"
    if hints:
        out += "\n### Suggestions\n\nThese do not block the pull request.\n\n" + "".join(f"- {hint}\n" for hint in hints)
    if todo:
        out = f"{ALMOST}\n\n" + "".join(f"- {one}\n" for one in todo) + f"\n---\n\n{out}"
    return out + f"\n<sub>Stuck, or is this comment wrong? Ask here and a person will answer. [How to contribute]({GUIDE})</sub>\n"


def checks(number, preview):
    pull = pr.api(f"pulls/{number}")
    if pull["state"] != "open":
        return print(f"#{number} is closed")
    head = pull["head"]["sha"]
    runs = [run for run in pr.latest_runs(head) if run["name"] != "self-check"]  # todo says what it found
    report = pr.build_report([run for run in runs if run["conclusion"] in FAILED], pr.fetch(number), head, None)
    files = pr.pages(f"pulls/{number}/files")
    changed = ([one.get("previous_filename", one["filename"]) for one in files if one["status"] != "added"],
               [one["filename"] for one in files if one["status"] in ("added", "renamed")])
    messages = [one["commit"]["message"] for one in pr.pages(f"pulls/{number}/commits")]
    old = bot_comment(number, "checks")
    text = checks_text(head, report, [run["name"] for run in runs if pr.unfinished(run)],
                       pr.hints(pull["title"], pull["body"] or "", messages, changed),
                       [] if pull["draft"] else unchecked(pull["body"] or ""), bool(old))
    if text is None:
        return print("nothing to say")
    text = f"{MARKER.format('checks')}\n{text}"
    if preview:
        print(text)
    elif old:
        pr.gh("api", "-X", "PATCH", f"repos/{pr.REPO}/issues/comments/{old['id']}", "-f", f"body={text}")
    else:
        pr.gh("api", f"repos/{pr.REPO}/issues/{number}/comments", "-f", f"body={text}")


def thanks_text(number, count, starred):
    """The comment for somebody's first merged pull request, or for one that earns a rank."""
    if count > 1:
        return (f"{MARKER.format('thanks')}\nMerged. That makes {count} merged pull requests, so you are hereby promoted to **{RANKS[count]}**. "
                "The post is unpaid, but the books are better for it. Thank you!\n")
    out = f"{MARKER.format('thanks')}\nMerged. Thank you for your first contribution!\n"
    if not starred:
        line = STAR_LINES[number % len(STAR_LINES)].format(star=f"[⭐ star](https://github.com/{pr.REPO})")
        out += f"\n<sub>{line} (Entirely optional, and the bot asks only once.)</sub>\n"
    return out


def thanks(sha, preview):
    pull = next((one for one in pr.api(f"commits/{sha}/pulls") if one["merge_commit_sha"] == sha), None)
    author = pull and pull["user"]["login"]
    if not pull or pull["user"]["type"] != "User" or author == pr.REPO.split("/")[0]:
        return print("not a contributor's pull request")
    number = pull["number"]
    merged = {one["number"] for one in pr.pages("pulls?state=closed") if one["merged_at"] and one["user"]["login"] == author}
    count = len(merged | {number})
    if count != 1 and count not in RANKS:
        return print("neither their first merged pull request nor one that earns a rank")
    if bot_comment(number, "thanks"):
        return print("already thanked")
    text = thanks_text(number, count, any(one["login"] == author for one in pr.pages("stargazers")))
    if preview:
        print(text)
    else:
        pr.gh("api", f"repos/{pr.REPO}/issues/{number}/comments", "-f", f"body={text}")


def pull_of(run):
    """The open pull request whose head a workflow run tested, or None if a newer push replaced it.

    The event lists no pull requests for a run from a fork."""
    branch = quote(f"{run['head_repository']['owner']['login']}:{run['head_branch']}", safe="")
    return next((one["number"] for one in pr.api(f"pulls?state=open&head={branch}") if one["head"]["sha"] == run["head_sha"]), None)


def self_test():
    assert len(set(STAR_LINES)) == len(STAR_LINES) and all(line.count("{star}") == 1 for line in STAR_LINES)
    template = (pr.ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    assert len(unchecked(template)) == len(unchecked(f"{SEAL}\n## What I checked myself\nN/A\n## AI assistance\n<!-- None -->")) == 3
    assert len(unchecked("")) == 2  # gh pr create --body skips the template
    signed = "## What I checked myself\r\n\r\nI read the page twice.\r\n\r\n## AI assistance\r\n\r\nNone"
    assert unchecked(signed) == [] and len(unchecked(f"> {SEAL} Delete\n{signed}")) == 1
    assert "signature is missing" in checks_text("a" * 40, {"failures": [], "conflicts": []}, [], [], ["Read it."], False)

    evil = "@everyone ``` </details> [x](https://example.com) `"
    bad = {"job": evil, "step": evil, "kind": "test", "where": evil, "fix": "Do this.", "reproduce": evil, "log": [evil, "x" * 900]}
    clean, broken = {"failures": [], "conflicts": []}, {"failures": [bad] * 7, "conflicts": ["a.rs"]}
    assert checks_text("a" * 40, clean, ["ci"], [], [], False) is None
    assert "Every check passed" in checks_text("a" * 40, clean, [], [], [], True)
    assert "Nothing has failed so far" in checks_text("a" * 40, clean, ["ci"], [], [], True)
    shown = checks_text("a" * 40, broken, [], ["Hint."], [], False)
    assert "7 failed steps" in shown and "2 more" in shown and "- Hint." in shown and "`a.rs`" in shown and len(shown) < 30000
    # Outside its code blocks, which four backticks close here, nothing of the pull request is live.
    outside = "".join(shown.split("````")[::2])
    assert "@" not in outside and "x" * 201 not in shown and "`(at)everyone ''' </details> [x](https://example.com) '`" in outside, outside
    assert "flaky" in failure_text({**bad, "kind": "flaky"})
    assert "\n@" not in failure_text({**bad, "kind": "infrastructure", "fix": evil}).split("````")[0]

    real, posted, state = pr.gh, [], {}

    def fake(*args, ok=True):
        if any(arg.startswith("body=") for arg in args):
            return posted.append(args)
        path = next(arg for arg in args if arg.startswith("repos/")).removeprefix(f"repos/{pr.REPO}/").split("?")[0]
        return json.dumps([state[path]] if "--slurp" in args else state[path])

    def merged(number, login, kind="User"):
        return {"number": number, "merge_commit_sha": f"m{number}", "merged_at": "x", "user": {"login": login, "type": kind}}

    def outcome():
        posted.clear()
        thanks("m9", False)
        return posted[0][-1] if posted else None

    try:
        pr.gh = fake
        mine = merged(9, "ada")
        state.update({"commits/m9/pulls": [mine], "pulls": [mine, merged(8, "bob")], "stargazers": [{"login": "bob"}], "issues/9/comments": []})
        assert STAR_LINES[9].split("{star}")[0] in outcome()
        state["stargazers"].append({"login": "ada"})
        assert "Thank you" in outcome() and "star" not in posted[0][-1]
        state["pulls"].append(merged(7, "ada"))
        assert outcome() is None
        state["pulls"].append(merged(6, "ada"))
        assert "**Auditor**" in outcome() and "star" not in posted[0][-1]
        del state["pulls"][-2:]
        state["issues/9/comments"] = [{"user": {"login": "ada"}, "body": MARKER.format("thanks")}]
        assert outcome()
        state["issues/9/comments"][0]["user"]["login"] = flaky.AUTHOR
        assert outcome() is None
        state["issues/9/comments"] = []
        for login, kind in ((pr.REPO.split("/")[0], "User"), ("dependabot[bot]", "Bot")):
            state["commits/m9/pulls"] = [merged(9, login, kind)]
            assert outcome() is None, login
        state["pulls"] = [{"number": 9, "head": {"sha": "new"}}]
        run = {"head_repository": {"owner": {"login": "ada"}}, "head_branch": "a&b", "head_sha": "new"}
        assert pull_of(run) == 9 and pull_of({**run, "head_sha": "old"}) is None
    finally:
        pr.gh = real
    print("self-test passed")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--self-test", action="store_true", help="test this script with a made-up GitHub")
    parser.add_argument("--preview", action="store_true", help="print the comment and post nothing")
    parser.add_argument("command", nargs="?", choices=("checks", "thanks", "self-check"))
    parser.add_argument("target", nargs="?", help="a pull request's number for checks, a commit for thanks; by default, the event's")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.command:
        parser.error("name a command")
    if args.command == "self-check":
        return self_check()
    target = args.target
    if args.command == "thanks":
        return thanks(target or os.environ["GITHUB_SHA"], args.preview)
    if not target:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        target = event["inputs"]["pr"] if event.get("inputs") else pull_of(event["workflow_run"])
    if not target:
        return print("no open pull request has this commit as its head")
    checks(int(target), args.preview)


if __name__ == "__main__":
    sys.exit(main())
