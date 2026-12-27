# SPDX-FileCopyrightText: The fiscalclock contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
"""Negative controls for the theorems about the Lean model in formal/ (ADR-0054).

Each control makes one mistake in the model's definitions and passes only if

1. the edited definitions still build;
2. Lean proves, from a counterexample, that the theorem's statement is now false.
   The statement is copied from the proof file and assumed as an axiom, and Lean
   derives ``False`` from it. So a proof that fails only because its script no
   longer matches does not count;
3. the build then reports a failed proof in the theorem or in a lemma that its
   proof uses, as Lean lists them. A timeout or a missing file does not count.

Every theorem that formal/README.md or formal/Axioms.lean names needs a control.

Standard library only. ``python -I scripts/lean_controls.py`` runs every control
and needs Lean, so it runs in ``.github/workflows/lean-controls.yml``; it edits
the definitions and restores them. ``--check`` builds nothing: it checks that every
theorem has a control and that every edit still fits the model.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

FORMAL = Path(__file__).resolve().parents[1] / "formal"
DEFINITIONS = [FORMAL / "FiscalModel" / name for name in ("Model.lean", "Periods.lean")]
# These two hold single cases (`example`, `#guard`), not theorems.
PROOFS = [path for path in sorted((FORMAL / "FiscalModel").glob("*.lean"))
          if path not in DEFINITIONS and not path.name.endswith("Examples.lean")]

# What the counterexamples share. `dec` evaluates a closed statement in Lean's kernel.
PRELUDE = """
import FiscalModel.Model
import FiscalModel.Periods
namespace FiscalModel
macro "dec" : term => `(by decide +kernel)
def january : Definition := ⟨.fixedDate 1 1 none, .monday⟩
def july : Definition := ⟨.fixedDate 7 1 none, .monday⟩
def leapDay : Definition := ⟨.fixedDate 2 29 (some .next), .monday⟩
def nrf : Definition := ⟨.weekBased .yearEnd 1 .last .nearest, .sunday⟩
def months : Calendar :=
  ⟨.rule (.fixedDate 1 1 none), .monday, .calendarMonths 1 [3, 3, 3, 3], none⟩
def weeks454 : Calendar :=
  ⟨.rule (.weekBased .yearEnd 1 .last .nearest), .sunday,
    .weekPattern [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4] [3, 3, 3, 3] (some 12) none, some 1⟩
"""

# (theorem, definition, the same with a mistake, counterexample, its proof of False)
CONTROLS = [
    ("Date.number_next", "- (y - 1) / 100 + (y - 1) / 400", "- (y - 1) / 100",
     "0400-12-31 and 0401-01-01 have the same day number",
     "exact absurd (Date.number_next ⟨400, 12, 31⟩ dec) dec"),
    ("Date.next_valid", "if x.day < daysInMonth", "if x.day ≤ daysInMonth",
     "the day after 31 January is 32 January",
     "exact absurd (Date.next_valid ⟨2023, 1, 31⟩ dec) dec"),
    ("Date.number_day_one", "365 * (y - 1)", "365 * y",
     "0001-01-01 is day 366",
     "exact absurd Date.number_day_one dec"),
    ("boundary_spec", "if (weekday t - w) % 7 ≤ 3", "if (weekday t - w) % 7 ≤ 4",
     "the Monday nearest to a Friday is four days before it, not three after",
     "exact absurd (boundary_spec (w := 0) 5 .nearest dec dec).2.1 dec"),
    ("secondWeekStart_spec", "i.start + 1 + (s - weekday (i.start + 1)) % 7", "i.start + (s - weekday i.start) % 7",
     "week 2 of a year that starts on a Monday, with weeks from Monday, starts on day 1",
     "exact absurd (secondWeekStart_spec (s := 0) ⟨1, 366⟩ dec dec).2.1 dec"),
    ("fixedDate_year_length", "| some .next => dayNumber y m (daysInMonth y m) + 1",
     "| some .next => dayNumber y m (daysInMonth y m) + 2",
     "the year from 29 February 2023 starts on 2 March and has 364 days",
     "exact absurd (fixedDate_year_length leapDay dec rfl 2023) dec"),
    ("weekBased_year_length", "(targetDay y m d) rule + 1⟩", "(targetDay y m d) rule⟩",
     "the NRF year with anchor year 2024 has 370 days",
     "exact absurd (weekBased_year_length nrf dec rfl 2024) dec"),
    ("weekBased_whole_weeks", "secondWeekStart s i + 6) / 7", "secondWeekStart s i + 7) / 7",
     "the NRF year with anchor year 2024 has 54 weeks",
     "exact absurd (weekBased_whole_weeks nrf dec rfl 2024).1 dec"),
    ("week_within", "min (secondWeekStart s i + 7 * (k - 1)) i.endExclusive", "secondWeekStart s i + 7 * (k - 1)",
     "week 1 of a two-day year has seven days",
     "exact absurd (week_within 0 ⟨1, 3⟩ dec (k := 1) dec dec).2.2 dec"),
    ("exactly_one_year_and_week", "i.start ≤ n ∧ n < i.endExclusive", "i.start ≤ n ∧ n ≤ i.endExclusive",
     "2025-01-01 is in the calendar years 2024 and 2025",
     """obtain ⟨y, _, unique, _⟩ := exactly_one_year_and_week january dec (dayNumber 2025 1 1)
  have a := unique 2024 dec
  have b := unique 2025 dec
  omega"""),
    ("supported_day_in_exactly_one_year_and_week", "7 * (k - 2),", "7 * (k - 2) - 1,",
     "Sunday 2025-01-05 is in weeks 1 and 2, with weeks from Monday",
     """obtain ⟨y, _, _, year, k, _, week⟩ := supported_day_in_exactly_one_year_and_week january dec
    (dayNumber 2025 1 5) ⟨2025, dec, dec⟩
  have e := year 2025 dec
  subst e
  have a := week 1 ⟨dec, dec, dec⟩
  have b := week 2 ⟨dec, dec, dec⟩
  omega"""),
    ("locate_eq_some_iff", "else 2 + (n - secondWeekStart s i) / 7", "else 1 + (n - secondWeekStart s i) / 7",
     "`locate` puts 2025-01-06, the first day of week 2, in week 1",
     "exact absurd ((locate_eq_some_iff january dec (dayNumber 2025 1 6) 2025 1).1 dec).2.2.2.2 dec"),
    ("locate_eq_none_iff", "(g + 1)).start then g\n", "(g + 1)).start then g + 1\n",
     "`locate` finds nothing for 9999-03-01, in the last supported year from 1 July",
     "exact (locate_eq_none_iff july dec (dayNumber 9999 3 1)).1 dec ⟨9998, dec, dec⟩"),
    ("firstTarget_spec", "if n ≤ targetDay (g + 1) m d", "if n < targetDay (g + 1) m d",
     "the first 1 July on or after 2024-07-01 is in 2025",
     """exact absurd ((firstTarget_spec (m := 7) (.day 1) (dayNumber 2024 7 1) dec dec dec).2.2 2024 dec)
    dec"""),
    ("first_of_next_month", "m = 8 then 212", "m = 8 then 211",
     "1 August 2023 has the day number of 31 July",
     "exact absurd (first_of_next_month (12 * 2023 + 6)) dec"),
    ("regular_periods_tile", "if year.length = 371", "if year.length = 364",
     "the last period of the 53-week NRF year with anchor year 2024 ends a week before the year",
     """obtain ⟨_, _, _, _, i, last, ends⟩ :=
    regular_periods_tile weeks454 ⟨dec, trivial⟩ (y := 2024) dec
  have e := congrArg (Option.map Interval.endExclusive) last
  exact absurd (e.trans (congrArg some ends)) dec"""),
    ("special_period_empty", "some ⟨(c.yearBounds y).endExclusive, (c.yearBounds y).endExclusive⟩",
     "some ⟨(c.yearBounds y).endExclusive, (c.yearBounds y).endExclusive + 1⟩",
     "a special period holds the day after the year",
     """exact special_period_empty weeks454 2024 13
    ⟨(weeks454.yearBounds 2024).endExclusive, (weeks454.yearBounds 2024).endExclusive + 1⟩ dec
    (weeks454.yearBounds 2024).endExclusive dec"""),
    ("exactly_one_year_period_and_week", ":: weeksFrom (a + 7 * (w : Int)) ws", ":: weeksFrom a ws",
     "day 31 of a 4-5-4 year is in periods 2 and 5, as every period's end is counted from the year's start",
     """obtain ⟨y, _, _, year, ⟨k, _, period⟩, _⟩ :=
    exactly_one_year_period_and_week weeks454 ⟨dec, trivial⟩
      ((weeks454.yearBounds 2023).start + 30) ⟨2023, dec, dec⟩
  have e := year 2023 dec dec
  subst e
  have a := period 2 ⟨⟨(weeks454.yearBounds 2023).start + 28, (weeks454.yearBounds 2023).start + 35⟩, dec, dec⟩
  have b := period 5 ⟨⟨(weeks454.yearBounds 2023).start + 28, (weeks454.yearBounds 2023).start + 35⟩, dec, dec⟩
  omega"""),
    ("calendar_locate_eq_some_iff", "(y, k + 1, weekOf", "(y, k, weekOf",
     "`locate` puts 2025-01-01 in period 0, not in period 1",
     """exact absurd ((calendar_locate_eq_some_iff months ⟨dec, trivial⟩ (dayNumber 2025 1 1) 2025 1 1).2
    ⟨dec, dec, ⟨⟨dayNumber 2025 1 1, dayNumber 2025 2 1⟩, dec, dec⟩, ⟨dec, dec, dec⟩⟩) dec"""),
    ("calendar_locate_eq_none_iff", "if a ≤ n ∧ n < b", "if a < n ∧ n < b",
     "`locate` finds nothing for 2025-01-01, the first day of a period",
     """exact (calendar_locate_eq_none_iff months ⟨dec, trivial⟩ (dayNumber 2025 1 1)).1 dec
    ⟨2025, dec, dec⟩"""),
]

BAD_DEFINITION = "the edited definitions do not build"
NOT_FALSE = "Lean does not confirm the counterexample"
NO_PROOF_ERROR = "no proof failed in the theorem or in a lemma that it uses"

# Edits that must not count as controls, tried first: (theorem, definition, edit, reason,
# what Lean says). The first has a type error. The second counts the same weeks in another
# way, so Lean must evaluate the counterexample and find that it is not one.
REJECTED = [
    ("weekBased_whole_weeks", "secondWeekStart s i + 6) / 7", "secondWeekStart s + 6) / 7", BAD_DEFINITION,
     "error: FiscalModel/Model.lean:"),
    ("weekBased_whole_weeks", "1 + (i.endExclusive - secondWeekStart s i + 6) / 7",
     "(i.endExclusive - secondWeekStart s i + 13) / 7", NOT_FALSE,
     "Tactic `decide` proved that the proposition"),
]

# Prints each theorem and then every declaration of the model that it uses.
DEPENDENCIES = """
import Lean
import FiscalModel
open Lean
partial def uses (env : Environment) (seen : Array Name) (n : Name) : Array Name :=
  let ours := (env.getModuleIdxFor? n).any fun i =>
    (`FiscalModel).isPrefixOf env.header.moduleNames[i.toNat]!
  if seen.contains n || !ours then seen
  else match env.find? n with
    | none => seen
    | some c =>
      let value := ((c.value? (allowOpaque := true)).map Expr.getUsedConstants).getD #[]
      (c.type.getUsedConstants ++ value).foldl (uses env) (seen.push n)
run_cmd
  for n in [NAMES] do
    IO.println (" ".intercalate ((uses (← getEnv) #[] n).toList.map toString))
"""

# The first line of an error says what kind it is.
LOCATED_ERROR = re.compile(r"^error: (?:\S*/)?FiscalModel/(\w+\.lean):(\d+):\d+: (.*)$", re.M)
# How Lean says that a goal is not proved. Anything else, such as a timeout, is not counted.
UNPROVED = re.compile(r"omega could not prove the goal|unsolved goals|(?:Application t|T)ype mismatch"
                      r"|Tactic `decide` proved that the proposition")


def owner(source, line):
    """The theorem that holds the line, or None."""
    # Only the first line of a declaration, or a comment between two, is not indented.
    heads = [text for text in source.splitlines()[:line] if text[:1].strip()]
    found = heads and re.match(r"theorem (\S+)", heads[-1])
    return found[1] if found else None


def proof_error(output, dependencies, sources):
    """The first failed proof in a build's output that is one of the dependencies, or None."""
    for file, line, message in LOCATED_ERROR.findall(output):
        name = owner(sources.get(file, ""), int(line))
        if name and f"FiscalModel.{name}" in dependencies and UNPROVED.match(message):
            return f"{name} ({file}:{line}): {message}"
    return None


def statement(theorem):
    """The theorem's binders and statement, as its proof file has them."""
    pattern = re.compile(rf"^theorem {re.escape(theorem)}( .*?) :=(?= |$)", re.M | re.S)
    return [text for path in PROOFS for text in pattern.findall(path.read_text(encoding="utf-8"))]


def self_test():
    sources = {"A.lean": "theorem one : P := by\n  omega\n\n/-- Two. -/\ntheorem two : Q :=\n  one\n\nexample : R := by\n  omega\n"}

    def found(output, dependencies=("FiscalModel.one",)):
        return proof_error(output, dependencies, sources)

    omega = "omega could not prove the goal:\na possible counterexample\n"
    assert found(f"✖ [5/29] Building\nerror: FiscalModel/A.lean:2:2: {omega}") == "one (A.lean:2): omega could not prove the goal:"
    assert found("error: FiscalModel/A.lean:1:22: unsolved goals\n⊢ P\n")
    # A theorem that is not used, a single case, a definition, and a file that is not a proof file.
    assert found(f"error: FiscalModel/A.lean:6:2: {omega}") is None
    assert found(f"error: FiscalModel/A.lean:9:2: {omega}") is None
    assert found(f"error: FiscalModel/Model.lean:2:2: {omega}") is None
    # A later error counts when an earlier one does not.
    assert found(f"error: FiscalModel/A.lean:6:2: {omega}error: FiscalModel/A.lean:2:2: {omega}")
    # Errors that say nothing about the statement, even when they quote a goal.
    for message in ("(deterministic) timeout at `omega`, maximum number of heartbeats (200000) has been reached",
                    "maximum recursion depth has been reached\nunsolved goals", "unexpected token 'by'; expected term",
                    "Unknown identifier `three`", "unknown module prefix 'Lean'",
                    "Invalid field notation: Type of\n  c\nis not known; cannot resolve field `value?`",
                    "to use this command, include `import Lean.Elab.Command`", "Tactic `split` failed: Could not split"):
        assert found(f"error: FiscalModel/A.lean:2:2: {message}\n") is None, message
    # An error in the text that this script gives to Lean, whatever it says.
    assert found(f"<stdin>:2:2: error: {omega}<stdin>:2:2: error(lean.invalidField): Invalid field notation\n") is None
    assert found("error: no such file or directory (error code: 2)\n  file: FiscalModel/A.lean\n") is None
    assert found(f"warning: FiscalModel/A.lean:2:2: {omega}") is None


def check():
    """What is wrong with the table above, as messages."""
    readme = (FORMAL / "README.md").read_text(encoding="utf-8")
    axioms = (FORMAL / "Axioms.lean").read_text(encoding="utf-8")
    claimed = set(re.findall(r"^#print axioms FiscalModel\.(\S+)$", axioms, re.M))
    # Rows of its tables whose first cell holds only names.
    for cell in re.findall(r"^\| ((?:`[\w.]+`(?:, )?)+) \|", readme, re.M):
        claimed |= set(re.findall(r"`([^`]+)`", cell))
    controlled = {theorem for theorem, *_ in CONTROLS}
    problems = [f"{theorem} has no control" for theorem in sorted(claimed - controlled)]
    problems += [f"{theorem} is not a main theorem" for theorem in sorted(controlled - claimed)]
    problems += [f"{theorem}: found {len(statement(theorem))} statements, not one"
                 for theorem in sorted(controlled) if len(statement(theorem)) != 1]
    for theorem, code, *_ in CONTROLS + REJECTED:
        found = sum(path.read_text(encoding="utf-8").count(code) for path in DEFINITIONS)
        if found != 1:
            problems.append(f"{theorem}: {code!r} occurs {found} times in the definitions, not once; update the control")
    return problems


def lake(*arguments, text=None):
    done = subprocess.run(["lake", *arguments], cwd=FORMAL, input=text, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8")
    return done.returncode, done.stdout


def attempt(theorem, code, mistake, refutation, dependencies, sources):
    """Whether the mistake makes the theorem's proof fail as it should, and what happened."""
    path = next(path for path in DEFINITIONS if code in path.read_text(encoding="utf-8"))
    original = path.read_bytes()
    try:
        path.write_bytes(original.replace(code.encode(), mistake.encode()))
        # The next step imports these two, so it must not run on an older build of them.
        status, output = lake("build", "FiscalModel.Model", "FiscalModel.Periods")
        if status:
            return False, f"{BAD_DEFINITION}\n{output}"
        status, output = lake("env", "lean", "--stdin", "-DwarningAsError=true", text=(
            f"{PRELUDE}\naxiom {theorem}{statement(theorem)[0]}\n\ntheorem refuted : False := by\n  {refutation}\n"))
        if status:
            return False, f"{NOT_FALSE}\n{output}"
        status, output = lake("build")
    finally:
        path.write_bytes(original)
    error = status and proof_error(output, dependencies, sources)
    return bool(error), error or f"{NO_PROOF_ERROR}\n{output}"


def main():
    self_test()
    problems = check()
    if problems:
        sys.exit("\n".join(problems))
    if "--check" in sys.argv[1:]:
        return
    # The unchanged model must build, or a failure below would not come from the mistake.
    status, output = lake("build", "--wfail")
    if status:
        sys.exit(f"the unchanged model does not build\n{output}")
    names = ", ".join(f"`FiscalModel.{theorem}" for theorem, *_ in CONTROLS)
    status, output = lake("env", "lean", "--stdin", text=DEPENDENCIES.replace("NAMES", names))
    uses = {line.split()[0]: set(line.split()) for line in output.splitlines() if line.startswith("FiscalModel.")}
    if status or uses.keys() != {f"FiscalModel.{theorem}" for theorem, *_ in CONTROLS}:
        sys.exit(f"cannot list what the theorems use\n{output}")
    sources = {path.name: path.read_text(encoding="utf-8") for path in PROOFS}
    refutations = {theorem: refutation for theorem, *_, refutation in CONTROLS}

    failures = 0
    for theorem, code, edit, reason, detail in REJECTED:
        _, result = attempt(theorem, code, edit, refutations[theorem], uses[f"FiscalModel.{theorem}"], sources)
        rejected = result.startswith(reason) and detail in result
        failures += not rejected
        print(f"{'PASS' if rejected else 'FAIL'} not a control: {code!r} -> {edit!r}\n  "
              f"{reason if rejected else result}", flush=True)
    for theorem, code, mistake, counterexample, refutation in CONTROLS:
        started = time.monotonic()
        passed, result = attempt(theorem, code, mistake, refutation, uses[f"FiscalModel.{theorem}"], sources)
        failures += not passed
        print(f"{'PASS' if passed else 'FAIL'} {theorem} ({time.monotonic() - started:.0f} s)\n"
              f"  {code!r} -> {mistake!r}\n  now false: {counterexample}\n  {result}", flush=True)
    print(f"{failures} of {len(REJECTED) + len(CONTROLS)} checks failed")
    sys.exit(bool(failures))


if __name__ == "__main__":
    main()
