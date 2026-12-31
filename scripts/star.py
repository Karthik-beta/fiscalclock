# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""What the pull request bot says to somebody who has not starred the repository.

It asks when something has just gone well: the checks pass, a failure is fixed, a
pull request is merged, or an issue is done. A hash picks a line and a small print
that suit the moment. After the person stars the repository, a receipt takes the
place of the ask.

A line may only state facts, and every small print says that the star is optional.
"""

import hashlib

OPEN, CLOSE = "<!-- star -->", "<!-- /star -->"

LINES = {
    "clean": (
        "Nothing to correct, so this bot had no reason to write. It wrote anyway, about a {star}.",
        "A clean set of checks. The bot prepared a list of complaints and now has nowhere to put it. Would you swap it for a {star}?",
        "Files changed: {files}. Failed checks: 0. {star}: pending.",
        "The checks looked for a problem and found none. The bot looked for your {star} and also found none.",
        "Unqualified opinion: everything is in order. Emphasis of matter: one {star} is missing.",
        "This is the quiet part, before a person arrives. Just you, the bot, and a {star} button.",
        "Every light is green. There is one more that turns yellow: {star}.",
        "Your code passed every check. Your {star} did not report a status.",
        "`AMBIGUOUS_LABEL`: the checks pass, yet no {star} was found. Candidates: forgot, busy, saving it for Q4.",
    ),
    "fixed": (
        "Red to green. That is the best colour change on GitHub, except perhaps the one on this {star} button.",
        "You fixed it. The bot saw the whole thing and would like to applaud, but it has no hands. Could you press {star} for both of you?",
        "The failure has been written off in full. Shall we open the next period with a {star}?",
        "Before: failing. After: passing. In between: you. That deserves a {star}, but the bot cannot give you one, so this is awkward.",
        "Nothing feels like a check that turns green. A {star} that turns yellow comes close.",
        "Turnaround of the quarter: this pull request. Turnaround we still hope for: your {star}.",
        "The bot takes back everything it said in this comment earlier. It would like a {star} for its honesty.",
        "Losses recovered, checks green, morale high. Good moment for a {star}.",
        "A bad quarter, then a recovery, all inside one pull request. Investors usually buy; you could just {star}.",
        "Failing checks are a half-open interval: they had a start, and you gave them an end. A {star} has a start and, we hope, no end.",
    ),
    "passed": (
        "While you wait for a person: the {star} button is open, and there is no queue.",
        "A review takes a while. A {star} takes a second. The bot has done the arithmetic.",
        "Things to do before the review: stretch, get some water, press {star}. In any order.",
        "The checks are happy. The bot is happy. You could be the {nth} person to press {star}, and then the counter is happy.",
        "Commits in this pull request: {commits}. Clicks needed for a {star}: 1.",
        "Now showing in the waiting room: one {star} button. Reviews are mixed, because nobody has reviewed it.",
        "The bot has read all of your checks and none of your thoughts. If you like the project, a {star} would settle it.",
        "You are {nth} in line for a {star}. There is no line. It is right there.",
        "Elevator music plays. A {star} button glows softly in the corner.",
        "This library never reads the clock, so it cannot say how long the review will take. It can say that {star} takes a second.",
        "This library has no concept of holidays, so the {star} button is open today.",
        "Forecast for the rest of the quarter: a review, with a chance of one {star}.",
    ),
    "merged": (
        "You are in the history of this project now. Would you like the project in yours? {star}",
        "Part of this repository is yours now. It is perfectly acceptable to {star} your own work.",
        "Lines added: {added}. Regrets: none, we hope. {star}?",
        "Files changed: {files}. Lives changed: the bot's, a little. {star}",
        "Your work is on `main`. A {star} makes it easy to find again when you want to show somebody.",
        "This spot is reserved for the {nth} {star}. The bot has been keeping it warm.",
        "Assets: one merged pull request. Liabilities: one {star}. Equity: our lasting respect, either way.",
        "Price of one {star}: 0.00. Payment terms: net whenever.",
        "Internal audit found one irregularity: excellent work, no {star}.",
        "The bot asked for a raise. It was told to ask for a {star} instead.",
        "Notes to the accounts, note 1: thank you. Note 2: one {star} is outstanding.",
        "Subsequent events: after the merge, the contributor may or may not press {star}.",
        "Your {star} is not overdue. It has merely been deferred to a later period.",
        "Roses are red, a quarter is thirteen weeks (sometimes fourteen), poetry is hard, {star}?",
        "You helped somebody you will never meet to get a date right. The bot thinks that is worth a {star}, and so might you.",
        "Pull request {number}: closed. The matter of the {star}: open.",
        "Closing entry: one {star} remains unreconciled. The auditors have agreed to look the other way.",
        "Some fiscal years have a 53rd week. This repository has room for one more {star}.",
        "Depreciation schedule for one {star}: none. They hold their value.",
        "Proposed accrual: one {star}, recognised in the period in which the pull request was merged.",
        "Astronomers find new stars with telescopes. We just read the list, and yours is not on it yet: {star}.",
        "Immaterial disclosure: one {star} is missing from the notes to the accounts.",
        "If a pull request is merged and nobody presses {star}, did the quarter really close?",
        "This library never reads the clock, by design. If it did, it would be {star} o'clock.",
        "Knock knock. Who's there? Week 53. Week 53 who? Exactly, everybody forgets it. Like the {star} button.",
        "`TIMESTAMP_REJECTED`: \"I'll do it later\" is not a civil date. {star}",
    ),
    "promoted": (
        "With a rank like that, you may {star} this repository on your own authority.",
        "Merged pull requests: {count}. Stars: 0. The bot has checked these figures several times and is starting to take it personally: {star}.",
        "The promotion comes with a corner office. It is a small office. It contains a {star} button.",
        "You know this project better than most people who gave it a {star}. Just an observation.",
        "First official duty in the new post: decide about the {star}. Take your time.",
        "{count} merges in, the bot assumes that you like it here. A {star} would confirm the estimate.",
        "At this point the {star} is a formality. The bot loves formalities.",
        "Senior staff may recognise a {star} in any period they like. This one is convenient.",
    ),
    "solved": (
        "You asked, and it got done. If that was good service, there is a {star} button for it.",
        "You took the time to write this down, and now it is closed. The bot is keeping one more item open: {star}.",
        "Issue {number}: settled in full. Tip jar: {star}.",
        "Other people will never know that you raised this first. The bot knows. The bot also knows about the {star} button.",
        "How did we do today? One {star} is the highest rating available. It is also the only one.",
        "Every fix starts with somebody who bothers to say something. This one was you. {star}?",
        "Your issue is closed. Your {star} is still open to discussion.",
        "If you plan to come back, a {star} remembers the way for you.",
        "Reported period: closed. Restatements: none expected. {star}: optional disclosure.",
    ),
}

# For a repository with 1 to 49 stars, where one more is a large share.
GROWTH = (
    "One more {star} would be growth of {growth}%. Analysts would call that a strong quarter.",
    "Stars so far: {stars}. With your {star}, up {growth}% in a single click.",
    "Where else does one click move a headline figure by {growth}%? {star}",
)

# Before a merge, the small print has to say that the review does not depend on the star.
BEFORE = (
    "Optional, and the review is the same either way.",
    "The reviewer does not count stars. Only the bot does, and the bot has no vote.",
    "It changes nothing about your review. It changes the bot's whole day.",
    "Not a check, not required, not even a suggestion with a deadline.",
    "Your pull request is judged on its content. So is this joke, sadly.",
    "No star, no problem: the review goes ahead just the same.",
    "Optional. If you press it, this comment will notice.",
    "The review does not depend on it. Press it and watch this comment change.",
)
AFTER = (
    "Entirely optional. The thanks above are not.",
    "Optional. If you press it, this comment will notice.",
    "No pressure: you have already done the hard part.",
    "Optional. Press it and watch this comment change.",
    "Say no and nothing happens. The bot will stare at the ledger for a while, that is all.",
    "Optional, free of charge, and reversible in the next period.",
    "You owe us nothing. The bot checked twice.",
    "Optional. The bot asks because it was built without shame.",
)

RECEIPTS = (
    "⭐ **Receipt.** One star, received in good condition. The books balance. Thank you!",
    "⭐ **Reconciled.** The missing star has been found, exactly where you put it. Thank you!",
    "⭐ **Star received.** The bot would shake your hand, but it has none. Thank you!",
    "⭐ **Audit closed.** No further stars are outstanding on this account. Thank you!",
    "⭐ **Posted to the ledger.** One star, no depreciation. Thank you!",
    "⭐ **Noticed.** One star, from you, to us. The bot is trying to stay professional about it. Thank you!",
    "⭐ **Entry corrected.** Stars outstanding: none. Mood of the bot: excellent. Thank you!",
    "⭐ **Confirmed.** You pressed it, and this comment noticed. Thank you!",
)


def pick(lines, *seed):
    return lines[int(hashlib.sha256(repr(seed).encode()).hexdigest(), 16) % len(lines)]


def ordinal(number):
    ending = "th" if number % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


def ask(moment, repo, stars, seed, **facts):
    lines = LINES[moment] + (GROWTH if 0 < stars < 50 else ())
    line = pick(lines, moment, seed).format(star=f"[⭐ star](https://github.com/{repo})", stars=stars, nth=ordinal(stars + 1),
                                            growth=round(100 / stars) if stars else None, **facts)
    small = pick(BEFORE if moment in ("clean", "fixed", "passed") else AFTER, "small print", seed)
    return f"{OPEN}\n{line}\n<sub>{small}</sub>\n{CLOSE}\n"


def receipt(body, seed):
    """A comment with a receipt in the place of its ask. A comment that never asked stays as it is."""
    before, opened, rest = body.partition(OPEN)
    _, closed, after = rest.partition(CLOSE)
    return f"{before}{OPEN}\n{pick(RECEIPTS, seed)}\n{CLOSE}{after}" if opened and closed else body
