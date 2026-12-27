-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Decide

/-!
The model's side of the comparison with the Rust core
(`crates/core/tests/lean_model.rs`). It reads one query per line from standard
input and writes each line back with the model's answer. A line is a definition or
a date, and a date belongs to the last definition before it:

    definition <year> <starts_on> <subdivision> <special_periods|none>
    <date>

    year:        fixed <month> <day> <none|clamp|next>
                 week <end|start> <month> <day|last> <rule>
                 table <boundaries>
    subdivision: months <month_start_day> <quarters>
                 pattern <periods> <quarters> <extra_week|none> none
                 pattern <periods> <quarters> <extra_week|none> <month> <day|last> <rule>
                 anchored <months> <day|last> <rule> <quarters>
                 table <boundaries> <quarters>

A list is separated by commas, and `-` is the empty list. The answer to a definition
is `VALID` or `INVALID`. The answer to a date is the fiscal year's start and
end_exclusive, then number, start and end_exclusive of the week, of the regular
period and of each special period of that year, or `OUT_OF_RANGE`.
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

def numbered (k : Int) (i : Interval) : String := s!" {k} {iso i.start} {iso i.endExclusive}"

def answer (c : Calendar) (n : Int) : String :=
  match c.locate n with
  | none => "OUT_OF_RANGE"
  | some (y, p, w) =>
    let i := c.yearBounds y
    let period := match c.periodBounds y p with
      | some b => numbered p b
      | none => " NO_PERIOD"
    -- One more than the four that the spec allows.
    let special := (List.range 5).filterMap fun j =>
      (c.specialBounds y (c.periodCount + j + 1)).map (numbered (c.periodCount + j + 1))
    s!"{iso i.start} {iso i.endExclusive}{numbered w (weekBounds c.startsOn.index i w)}{period}"
      ++ String.join special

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

def optional? {α : Type} (item : String → Option α) : String → Option (Option α)
  | "none" => some none
  | s => (item s).map some

def list? {α : Type} (item : String → Option α) : String → Option (List α)
  | "-" => some []
  | s => (s.splitOn ",").mapM item

/-- The `year` block and the words after it. -/
def year? : List String → Option (YearRule × List String)
  | "fixed" :: m :: d :: short :: rest => do
    return (.rule (.fixedDate (← m.toInt?) (← d.toInt?) (← shortMonth? short)), rest)
  | "week" :: edge :: m :: d :: rule :: rest => do
    return (.rule (.weekBased (← edge? edge) (← m.toInt?) (← anchorDay? d) (← rule? rule)), rest)
  | "table" :: b :: rest => do return (.table (← list? date? b), rest)
  | _ => none

/-- The `subdivision` block and the words after it. -/
def subdivision? : List String → Option (Subdivision × List String)
  | "months" :: d :: q :: rest => do
    return (.calendarMonths (← d.toInt?) (← list? String.toNat? q), rest)
  | "pattern" :: p :: q :: extra :: "none" :: rest => do
    return (.weekPattern (← list? String.toNat? p) (← list? String.toNat? q)
      (← optional? String.toNat? extra) none, rest)
  | "pattern" :: p :: q :: extra :: m :: d :: rule :: rest => do
    return (.weekPattern (← list? String.toNat? p) (← list? String.toNat? q)
      (← optional? String.toNat? extra)
      (some ⟨← m.toInt?, ← anchorDay? d, ← rule? rule⟩), rest)
  | "anchored" :: months :: d :: rule :: q :: rest => do
    return (.anchored (← list? String.toInt? months) (← anchorDay? d) (← rule? rule)
      (← list? String.toNat? q), rest)
  | "table" :: b :: q :: rest => do
    return (.table (← list? date? b) (← list? String.toNat? q), rest)
  | _ => none

def calendar? (words : List String) : Option Calendar := do
  match ← year? words with
  | (year, w :: rest) =>
    match ← subdivision? rest with
    | (subdivision, [special]) =>
      return ⟨year, ← weekday? w, subdivision, ← optional? String.toNat? special⟩
    | _ => none
  | _ => none

def main : IO UInt32 := do
  let input ← IO.getStdin
  -- The last definition, when it is valid.
  let mut current : Option Calendar := none
  repeat
    let raw ← input.getLine
    if raw.isEmpty then break
    let line := (raw.splitOn "\n").headD ""
    match line.splitOn " " with
    | "definition" :: words =>
      match calendar? words with
      | some c =>
        current := if c.Valid then some c else none
        IO.println s!"{line} {if current.isSome then "VALID" else "INVALID"}"
      | none =>
        IO.eprintln s!"cannot read the definition: {line}"
        return 1
    | _ =>
      match date? line with
      | some n => IO.println s!"{line} {(current.map (answer · n)).getD "INVALID_DEFINITION"}"
      | none =>
        IO.eprintln s!"cannot read the date: {line}"
        return 1
  return 0
