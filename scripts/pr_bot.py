# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""The bot that comments on contributors' pull requests, for pr-bot.yml.

- ``checks`` keeps one comment on an open pull request up to date: why its checks
  failed, how to correct and reproduce each failure, and the hints of pr.py. It
  writes nothing on a pull request that never had a problem.
- ``thanks`` thanks a contributor on their first merged pull request, and promotes
  them on their 3rd, 10th and 25th.
- ``solved`` thanks somebody on their first issue that is closed as completed, unless
  they have a merged pull request.
- ``starred`` puts a receipt in the place of each ask for a star after the person
  gives one. star.py has the asks: ``checks`` (on somebody's first three pull requests,
  once everything passes), ``thanks`` and ``solved`` make one, and only to a person who
  has not starred the repository.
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
import star

MARKER = "<!-- pr-bot {} -->"
FAILED = ("failure", "timed_out", "startup_failure")
SHOWN = 5  # failures described in full
GUIDE = f"https://github.com/{pr.REPO}/blob/main/CONTRIBUTING.md"

# The template's line that only a person deletes.
SEAL = "**Unaudited.**"
ALMOST = ("**The books are open, and one signature is missing: yours.** Only a person can do this part, and it takes a few minutes. "
          "Edit the description of the pull request; no new commit is needed.")
EARLY = 3  # how many pull requests of one person can ask for a star before the merge
RED = "<!-- red -->"  # in the comment from a failure until everything passes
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


def checks_text(head, report, waiting, hints, todo, had_comment, ask=""):
    """The comment, or None when there is nothing to say."""
    failures, conflicts = report["failures"], report["conflicts"]
    if not (failures or conflicts or hints or todo or had_comment or ask):
        return None
    running = f" Still to finish: {', '.join(map(flaky.code, waiting))}." if waiting else ""
    if failures:
        out = (f"**{len(failures)} failed {'step' if len(failures) == 1 else 'steps'}** on `{head[:9]}`.{running} "
               "Push a fix to the same branch: the checks run again, and this comment updates itself.\n")
    elif waiting:
        out = f"**Nothing has failed so far** on `{head[:9]}`.{running}\n"
    else:
        out = f"**Every check passed** on `{head[:9]}`. The next step is a person's review.\n"
    if ask:
        out += f"\n{ask}"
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


def post(number, kind, text, old, preview):
    text = f"{MARKER.format(kind)}\n{text}"
    if preview:
        print(text)
    elif old:
        pr.gh("api", "-X", "PATCH", f"repos/{pr.REPO}/issues/comments/{old['id']}", "-f", f"body={text}")
    else:
        pr.gh("api", f"repos/{pr.REPO}/issues/{number}/comments", "-f", f"body={text}")


def star_text(moment, user, number, old=None, **facts):
    """The ask for somebody who has not starred the repository, a receipt for one who did after the ask, or nothing."""
    if not contributor(user):
        return ""
    gazers = {one["login"] for one in pr.pages("stargazers")}
    if user["login"] not in gazers:
        return star.ask(moment, pr.REPO, len(gazers), (number, facts.pop("head", "")), number=number, **facts)
    return star.receipt(star.OPEN + star.CLOSE, number) + "\n" if old and star.OPEN in old["body"] else ""


def contributor(user):
    return user["type"] == "User" and user["login"] != pr.REPO.split("/")[0]


def size(pull):
    return {"files": pull["changed_files"], "added": pull["additions"], "commits": pull["commits"]}


def merged_by(author):
    return {one["number"] for one in pr.pages("pulls?state=closed") if one["merged_at"] and one["user"]["login"] == author}


def passed_text(pull, old):
    """The ask on a pull request with nothing left to correct. After somebody's third pull request it stops."""
    number, user = pull["number"], pull["user"]
    if sum(one["user"]["login"] == user["login"] and one["number"] < number for one in pr.pages("pulls?state=all")) >= EARLY:
        return ""
    moment = "clean" if not old else "fixed" if RED in old["body"] else "passed"
    return star_text(moment, user, number, old, head=pull["head"]["sha"], **size(pull))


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
    waiting = [run["name"] for run in runs if pr.unfinished(run)]
    todo = [] if pull["draft"] else unchecked(pull["body"] or "")
    failures = report["failures"]
    passed = (runs and all(run["conclusion"] in ("success", "skipped", "neutral") for run in runs)
              and not (report["conflicts"] or todo or pull["draft"]))
    text = checks_text(head, report, waiting, pr.hints(pull["title"], pull["body"] or "", messages, changed), todo, bool(old),
                       passed_text(pull, old) if passed else "")
    if text is None:
        return print("nothing to say")
    if failures or not passed and old and RED in old["body"]:
        text += f"{RED}\n"
    post(number, "checks", text, old, preview)


def thanks_text(count, ask):
    """The comment for somebody's first merged pull request, or for one that earns a rank."""
    out = "**Merged.** Thank you for your first contribution!\n"
    if count > 1:
        out = (f"**Merged.** That makes {count} merged pull requests, so you are hereby promoted to **{RANKS[count]}**. "
               "The post is unpaid, but the books are better for it. Thank you!\n")
    return f"{out}\n{ask}" if ask else out


def thanks(sha, preview):
    pull = next((one for one in pr.api(f"commits/{sha}/pulls") if one["merge_commit_sha"] == sha), None)
    if not pull or not contributor(pull["user"]):
        return print("not a contributor's pull request")
    number = pull["number"]
    count = len(merged_by(pull["user"]["login"]) | {number})
    if count != 1 and count not in RANKS:
        return print("neither their first merged pull request nor one that earns a rank")
    if bot_comment(number, "thanks"):
        return print("already thanked")
    ask = star_text("merged" if count == 1 else "promoted", pull["user"], number, count=count, **size(pr.api(f"pulls/{number}")))
    post(number, "thanks", thanks_text(count, ask), None, preview)


def solved(number, preview):
    issue = pr.api(f"issues/{number}")
    author = issue["user"]["login"]
    if issue["state_reason"] != "completed" or "pull_request" in issue or not contributor(issue["user"]):
        return print("not a contributor's completed issue")
    done = {one["number"] for one in pr.pages(f"issues?state=closed&creator={author}")
            if one["state_reason"] == "completed" and "pull_request" not in one}
    if done - {number} or merged_by(author) or bot_comment(number, "solved"):
        return print("already thanked, here or elsewhere")
    ask = star_text("solved", issue["user"], number)
    post(number, "solved", "**Done.** Thank you for opening this issue!\n" + (f"\n{ask}" if ask else ""), None, preview)


def starred(login, preview):
    for one in pr.pages(f"issues?state=all&creator={login}"):
        for comment in pr.pages(f"issues/{one['number']}/comments"):
            text = star.receipt(comment["body"], one["number"])
            if comment["user"]["login"] != flaky.AUTHOR or text == comment["body"]:
                continue
            if preview:
                print(text)
            else:
                pr.gh("api", "-X", "PATCH", f"repos/{pr.REPO}/issues/comments/{comment['id']}", "-f", f"body={text}")


def pull_of(run):
    """The open pull request whose head a workflow run tested, or None if a newer push replaced it.

    The event lists no pull requests for a run from a fork."""
    branch = quote(f"{run['head_repository']['owner']['login']}:{run['head_branch']}", safe="")
    return next((one["number"] for one in pr.api(f"pulls?state=open&head={branch}") if one["head"]["sha"] == run["head_sha"]), None)


def self_test():
    everything = [line for lines in star.LINES.values() for line in lines]
    assert len(set(everything)) == len(everything) and all(line.count("{star}") == 1 for line in (*everything, *star.GROWTH))
    facts = {"number": 9, "files": 2, "added": 30, "commits": 1}
    for moment in star.LINES:
        asks = {star.ask(moment, pr.REPO, stars, seed, **facts, **({"count": 3} if moment == "promoted" else {}))
                for stars in (0, 2, 112) for seed in range(300)}
        assert len(asks) > 60 and not any("{" in one or "None" in one for one in asks), moment
    assert [star.ordinal(n) for n in (1, 2, 3, 4, 11, 21, 112)] == ["1st", "2nd", "3rd", "4th", "11th", "21st", "112th"]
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
            posted.append(args)
            return None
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
        state["pulls/9"] = {**mine, "changed_files": 2, "additions": 30, "commits": 1, "head": {"sha": "s"}}
        state.update({"commits/m9/pulls": [mine], "pulls": [mine, merged(8, "bob")], "stargazers": [{"login": "bob"}], "issues/9/comments": []})
        assert star.OPEN in outcome() and "star](" in posted[0][-1]
        state["stargazers"].append({"login": "ada"})
        assert "Thank you" in outcome() and star.OPEN not in posted[0][-1]
        state["pulls"].append(merged(7, "ada"))
        assert outcome() is None
        state["pulls"].append(merged(6, "ada"))
        assert "**Auditor**" in outcome() and star.OPEN not in posted[0][-1]
        state["stargazers"].pop()
        assert "**Auditor**" in outcome() and star.OPEN in posted[0][-1]
        assert passed_text({**state["pulls/9"], "number": 5}, None).startswith(star.OPEN)
        assert passed_text({**state["pulls/9"], "number": 10}, None) == ""  # their fourth
        assert passed_text({**state["pulls/9"], "number": 5, "user": {"login": "x[bot]", "type": "Bot"}}, None) == ""
        del state["pulls"][-2:]

        asked = f"before {star.ask('merged', pr.REPO, 2, 9, **facts)} after"
        state["issues"] = [{"number": 9}]
        state["issues/9/comments"] = [{"id": 1, "user": {"login": "ada"}, "body": asked}, {"id": 2, "user": {"login": flaky.AUTHOR}, "body": asked},
                                      {"id": 3, "user": {"login": flaky.AUTHOR}, "body": "no ask"}]
        posted.clear()
        starred("ada", False)
        assert len(posted) == 1 and posted[0][3].endswith("/2") and "star](" not in posted[0][-1], posted
        assert posted[0][-1].startswith("body=before ") and posted[0][-1].endswith(" after")
        state["stargazers"].append({"login": "ada"})
        assert star_text("passed", mine["user"], 9, {"body": asked}) in posted[0][-1]
        state["stargazers"].pop()

        def closed(author="ada", reason="completed", others=()):
            state["issues/4"] = {"number": 4, "state_reason": reason, "user": {"login": author, "type": "User"}}
            state["issues"], state["issues/4/comments"] = [state["issues/4"], *others], []
            posted.clear()
            solved(4, False)
            return posted[0][-1] if posted else None

        assert closed() is None  # their merged pull request was thanked
        state["pulls"] = []
        assert "**Done.**" in closed() and star.OPEN in posted[0][-1]
        assert star.OPEN not in closed("bob")
        assert closed(reason="not_planned") is closed(pr.REPO.split("/")[0]) is None
        assert closed(others=[{**state["issues/4"], "number": 3, "state_reason": "completed"}]) is None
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
    parser.add_argument("command", nargs="?", choices=("checks", "thanks", "solved", "starred", "self-check"))
    parser.add_argument("target", nargs="?", help="a pull request for checks, a commit for thanks, an issue for solved, "
                                                         "a login for starred; by default, the event's")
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
    event = {} if target else json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    if args.command == "solved":
        return solved(int(target or event["issue"]["number"]), args.preview)
    if args.command == "starred":
        return starred(target or event["sender"]["login"], args.preview)
    if not target:
        target = event["inputs"]["pr"] if event.get("inputs") else pull_of(event["workflow_run"])
    if not target:
        return print("no open pull request has this commit as its head")
    checks(int(target), args.preview)


if __name__ == "__main__":
    sys.exit(main())
