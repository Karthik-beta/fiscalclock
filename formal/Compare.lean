-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-!
The model's side of the comparison with the Rust core
(`crates/core/tests/lean_model.rs`). It reads one query per line from standard
input and writes each line back with the model's answer:

    fixed <month> <day> <none|clamp|next> <starts_on> <date>
    week <end|start> <month> <day|last> <rule> <starts_on> <date>

The answer is the fiscal year's start and end_exclusive, the week number and the
week's start and end_exclusive, or `OUT_OF_RANGE`.
-/

open FiscalModel

def pad (width : Nat) (n : Int) : String :=
  let s := toString n
  String.ofList (List.replicate (width - s.length) '0') ++ s

/-- The `YYYY-MM-DD` date of a day number. The result is checked against the
model's own `Date.number`, so a wrong inverse shows up as a difference. -/
def iso (n : Int) : String :=
  let g := 400 * n / 146097 + 1
  let y := if n ≤ daysBeforeYear g then g - 1 else if n ≤ daysBeforeYear (g + 1) then g else g + 1
  let r := n - daysBeforeYear y
  let months : List Int := [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]
  let m := (months.find? fun m => decide (daysBeforeMonth y m < r)).getD 1
  let x : Date := ⟨y, m, r - daysBeforeMonth y m⟩
  if x.Valid ∧ x.number = n then s!"{pad 4 x.year}-{pad 2 x.month}-{pad 2 x.day}"
  else s!"NO_DATE({n})"

def answer (c : Definition) (n : Int) : String :=
  if ¬ c.Valid then "INVALID_DEFINITION"
  else match c.locate n with
    | none => "OUT_OF_RANGE"
    | some (y, k) =>
      let i := c.yearBounds y
      let w := weekBounds c.startsOn.index i k
      s!"{iso i.start} {iso i.endExclusive} {k} {iso w.start} {iso w.endExclusive}"

def weekday? : String → Option Weekday
  | "monday" => some .monday
  | "tuesday" => some .tuesday
  | "wednesday" => some .wednesday
  | "thursday" => some .thursday
  | "friday" => some .friday
  | "saturday" => some .saturday
  | "sunday" => some .sunday
  | _ => none

def shortMonth? : String → Option (Option ShortMonth)
  | "none" => some none
  | "clamp" => some (some .clamp)
  | "next" => some (some .next)
  | _ => none

def edge? : String → Option Edge
  | "end" => some .yearEnd
  | "start" => some .yearStart
  | _ => none

def anchorDay? : String → Option AnchorDay
  | "last" => some .last
  | s => s.toInt?.map .day

def rule? : String → Option AnchorRule
  | "last" => some .last
  | "first" => some .first
  | "nearest" => some .nearest
  | _ => none

/-- The day number of a `YYYY-MM-DD` date. -/
def date? (s : String) : Option Int :=
  match (s.splitOn "-").mapM String.toInt? with
  | some [y, m, d] => some (dayNumber y m d)
  | _ => none

def query? : List String → Option (Definition × Int)
  | ["fixed", m, d, short, w, date] => do
    let year := YearBlock.fixedDate (← m.toInt?) (← d.toInt?) (← shortMonth? short)
    return (⟨year, ← weekday? w⟩, ← date? date)
  | ["week", edge, m, d, rule, w, date] => do
    let year := YearBlock.weekBased (← edge? edge) (← m.toInt?) (← anchorDay? d) (← rule? rule)
    return (⟨year, ← weekday? w⟩, ← date? date)
  | _ => none

def main : IO UInt32 := do
  let input ← IO.getStdin
  repeat
    let raw ← input.getLine
    if raw.isEmpty then break
    let line := (raw.splitOn "\n").headD ""
    match query? (line.splitOn " ") with
    | some (c, n) => IO.println s!"{line} {answer c n}"
    | none =>
      IO.eprintln s!"cannot read the query: {line}"
      return 1
  return 0
