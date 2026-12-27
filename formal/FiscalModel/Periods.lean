-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-!
Stage 2 of the model: table years and the periods of every subdivision. A `Calendar`
is a definition without `exceptions`. "Reading N" marks a place where the spec leaves
something open; `formal/README.md` lists them.

The day numbers in a table stand for its `YYYY-MM-DD` strings. Every integer from
`dayNumber 1 1 2` to `dayNumber 9999 12 31` is the number of a date, by
`Date.number_next`.
-/

namespace FiscalModel

/-! ## Runs of days cut at given places

`a` is the first day and `r` lists where each piece ends, so the pieces are `[a, r₁)`,
`[r₁, r₂)` and so on. -/

/-- Each cut is after the one before it. -/
def Incr : Int → List Int → Prop
  | _, [] => True
  | a, b :: r => a < b ∧ Incr b r

instance decidableIncr : (a : Int) → (r : List Int) → Decidable (Incr a r)
  | _, [] => .isTrue trivial
  | a, b :: r =>
    have := decidableIncr b r
    inferInstanceAs (Decidable (a < b ∧ Incr b r))

/-- Where the last piece ends. -/
def lastCut : Int → List Int → Int
  | a, [] => a
  | _, b :: r => lastCut b r

/-- Piece `k`, counted from 0. -/
def piece? : Int → List Int → Nat → Option Interval
  | _, [], _ => none
  | a, b :: _, 0 => some ⟨a, b⟩
  | _, b :: r, k + 1 => piece? b r k

/-- The piece that holds day `n`. -/
def findPiece (n : Int) : Int → List Int → Option Nat
  | _, [] => none
  | a, b :: r => if a ≤ n ∧ n < b then some 0 else (findPiece n b r).map (· + 1)

/-! ## Definitions -/

/-- The `year` block: a rule of stage 1, or `type: "table"` with its `boundaries`. -/
inductive YearRule where
  | rule (block : YearBlock)
  | table (boundaries : List Int)
deriving Repr, DecidableEq

/-- `stub.anchor`. `stub.absorb` has one value, which `Calendar.periodEnds` implements. -/
structure StubAnchor where
  month : Int
  day : AnchorDay
  rule : AnchorRule
deriving Repr, DecidableEq

inductive Subdivision where
  | calendarMonths (monthStartDay : Int) (quarters : List Nat)
  | weekPattern (periods quarters : List Nat) (extraWeek : Option Nat) (stub : Option StubAnchor)
  | anchored (months : List Int) (day : AnchorDay) (rule : AnchorRule) (quarters : List Nat)
  | table (boundaries : List Int) (quarters : List Nat)
deriving Repr, DecidableEq

structure Calendar where
  year : YearRule
  startsOn : Weekday
  subdivision : Subdivision
  specialPeriods : Option Nat
deriving Repr, DecidableEq

/-! ### Block-level checks -/

/-- The rules for the `boundaries` of a table. -/
def EntriesOk (b : List Int) : Prop :=
  2 ≤ b.length ∧ (∀ e ∈ b, dayNumber 1 1 2 ≤ e ∧ e ≤ dayNumber 9999 12 31) ∧
    match b with
    | [] => False
    | a :: r => Incr a r

instance (b : List Int) : Decidable (EntriesOk b) := by
  unfold EntriesOk
  cases b <;> infer_instance

/-- `quarters`: positive integers that sum to the number of periods. -/
def QuartersOk (quarters : List Nat) (periods : Nat) : Prop :=
  (∀ q ∈ quarters, 1 ≤ q) ∧ quarters.sum = periods

/-- `periods`: 4, 12 or 13 positive integers that sum to 52. -/
def PatternOk (periods : List Nat) : Prop :=
  (periods.length = 4 ∨ periods.length = 12 ∨ periods.length = 13) ∧
    (∀ w ∈ periods, 1 ≤ w) ∧ periods.sum = 52

instance (q : List Nat) (n : Nat) : Decidable (QuartersOk q n) :=
  inferInstanceAs (Decidable (_ ∧ _))

instance (p : List Nat) : Decidable (PatternOk p) :=
  inferInstanceAs (Decidable (_ ∧ _ ∧ _))

def YearRule.Ok : YearRule → Prop
  | .rule block => block.Valid
  | .table b => EntriesOk b

instance : (y : YearRule) → Decidable y.Ok
  | .rule block => inferInstanceAs (Decidable block.Valid)
  | .table b => inferInstanceAs (Decidable (EntriesOk b))

/-- The fields of each subdivision, and the year types it is allowed in. -/
def Subdivision.Ok (year : YearRule) : Subdivision → Prop
  | .calendarMonths day q =>
      match year with
      | .rule (.fixedDate _ d _) => 1 ≤ day ∧ day ≤ 31 ∧ day = d ∧ QuartersOk q 12
      | _ => False
  | .weekPattern p q extra stub =>
      match year, extra, stub with
      | .rule (.weekBased ..), some e, none =>
          PatternOk p ∧ QuartersOk q p.length ∧ 1 ≤ e ∧ e ≤ p.length
      | .rule (.fixedDate ..), none, some s =>
          PatternOk p ∧ QuartersOk q p.length ∧ 1 ≤ s.month ∧ s.month ≤ 12 ∧ s.day.Valid
      | _, _, _ => False
  | .anchored months day _ q =>
      match year with
      | .rule (.weekBased ..) =>
          (months.length = 4 ∨ months.length = 12) ∧ (∀ m ∈ months, 1 ≤ m ∧ m ≤ 12) ∧
            day.Valid ∧ QuartersOk q months.length
      | _ => False
  | .table b q => EntriesOk b ∧ ∀ x ∈ q, 1 ≤ x

instance (year : YearRule) (s : Subdivision) : Decidable (s.Ok year) := by
  unfold Subdivision.Ok
  repeat' split
  all_goals infer_instance

/-- `special_periods`: 1 to 4, and not in a `table` subdivision. -/
def SpecialOk (s : Subdivision) : Option Nat → Prop
  | none => True
  | some j =>
      1 ≤ j ∧ j ≤ 4 ∧
        match s with
        | .table .. => False
        | _ => True

instance (s : Subdivision) (j : Option Nat) : Decidable (SpecialOk s j) := by
  unfold SpecialOk
  repeat' split
  all_goals infer_instance

def Calendar.BlockValid (c : Calendar) : Prop :=
  c.year.Ok ∧ c.subdivision.Ok c.year ∧ SpecialOk c.subdivision c.specialPeriods

instance (c : Calendar) : Decidable c.BlockValid := inferInstanceAs (Decidable (_ ∧ _ ∧ _))

/-! ## Fiscal years -/

/-- Year `y` of a table, counted from 0. -/
def tableYear : List Int → Int → Interval
  | [], _ => ⟨0, 0⟩
  | a :: r, y => (piece? a r y.toNat).getD ⟨0, 0⟩

/-- The `year` block produces fiscal year `y`: every year for a rule, the listed ones for
a table. -/
def Calendar.Produces (c : Calendar) (y : Int) : Prop :=
  match c.year with
  | .rule _ => True
  | .table b => 0 ≤ y ∧ y.toNat + 1 < b.length

instance (c : Calendar) (y : Int) : Decidable (c.Produces y) := by
  unfold Calendar.Produces
  split <;> infer_instance

def Calendar.yearBounds (c : Calendar) (y : Int) : Interval :=
  match c.year with
  | .rule block => (Definition.mk block c.startsOn).yearBounds y
  | .table b => tableYear b y

/-- From the first to the last entry of a table. -/
def tableSpan : List Int → Interval
  | [] => ⟨0, 0⟩
  | a :: r => ⟨a, lastCut a r⟩

/-- `y` is a fiscal year of the calendar: the `year` block produces it, and it lies between
the first and last entry of a `table` subdivision, if there is one. -/
def Calendar.IsYear (c : Calendar) (y : Int) : Prop :=
  c.Produces y ∧
    match c.subdivision with
    | .table b _ =>
        (tableSpan b).start ≤ (c.yearBounds y).start ∧
          (c.yearBounds y).endExclusive ≤ (tableSpan b).endExclusive
    | _ => True

instance (c : Calendar) (y : Int) : Decidable (c.IsYear y) := by
  unfold Calendar.IsYear
  split <;> infer_instance

/-- Wholly between 0001-01-02 and 9999-12-30, both included (Reading 2). -/
def InSpan (i : Interval) : Prop :=
  dayNumber 1 1 2 ≤ i.start ∧ i.endExclusive - 1 ≤ dayNumber 9999 12 30

instance (i : Interval) : Decidable (InSpan i) := inferInstanceAs (Decidable (_ ∧ _))

def Calendar.Supported (c : Calendar) (y : Int) : Prop := c.IsYear y ∧ InSpan (c.yearBounds y)

instance (c : Calendar) (y : Int) : Decidable (c.Supported y) :=
  inferInstanceAs (Decidable (_ ∧ _))

/-- The day is in a supported fiscal year of the calendar. -/
def Calendar.SupportedDay (c : Calendar) (n : Int) : Prop :=
  ∃ y, c.Supported y ∧ (c.yearBounds y).Contains n

/-! ## Regular periods -/

/-- First day of a fiscal month. Months are counted as `12 * year + (month - 1)`. -/
def monthStart (day : Int) (short : Option ShortMonth) (t : Int) : Int :=
  fixedStart (t / 12) (t % 12 + 1) day short

/-- The first days of the `j` fiscal months after month `t`. -/
def monthsAfter (day : Int) (short : Option ShortMonth) (t : Int) : Nat → List Int
  | 0 => []
  | j + 1 => monthStart day short (t + 1) :: monthsAfter day short (t + 1) j

/-- Where periods of whole weeks end when the first starts on `a`. -/
def weeksFrom (a : Int) : List Nat → List Int
  | [] => []
  | w :: ws => (a + 7 * (w : Int)) :: weeksFrom (a + 7 * (w : Int)) ws

/-- One more week in period `k`, counted from 0. -/
def addWeek : List Nat → Nat → List Nat
  | [], _ => []
  | w :: ws, 0 => (w + 1) :: ws
  | w :: ws, k + 1 => w :: addWeek ws k

/-- The first date on or after day `n` that is day `d` of month `m`. The quotient is close
to the calendar year of `n`; `firstTarget_spec` proves that four years suffice. -/
def firstTarget (m : Int) (d : AnchorDay) (n : Int) : Int :=
  let g := 400 * n / 146097
  if n ≤ targetDay g m d then targetDay g m d
  else if n ≤ targetDay (g + 1) m d then targetDay (g + 1) m d
  else if n ≤ targetDay (g + 2) m d then targetDay (g + 2) m d
  else targetDay (g + 3) m d

/-- Where the periods of an `anchored` subdivision end. The first target is on or after
day `n`, and each later one is after the target before it. -/
def anchoredEnds (w : Int) (d : AnchorDay) (rule : AnchorRule) : Int → List Int → List Int
  | _, [] => []
  | n, m :: ms =>
      (boundary w (firstTarget m d n) rule + 1) ::
        anchoredEnds w d rule (firstTarget m d n + 1) ms

/-- The day after the anchor date of a stub year, on which period 2 starts. -/
def Calendar.stubGrid (c : Calendar) (s : StubAnchor) (y : Int) : Int :=
  boundary (dayBefore c.startsOn.index) (firstTarget s.month s.day (c.yearBounds y).start) s.rule
    + 1

/-- Periods 2 to `n - 1`. -/
def middle (periods : List Nat) : List Nat := periods.tail.dropLast

/-- The day after the last day of each regular period of year `y`, in order. Period 1 starts
on the year's first day, and each later period on the day after the one before ends.

In a table, period `k` is the `k`-th listed period that starts on or after the year's first
day. That day is itself listed in a valid definition, so the first entry on or after it is
where period 1 starts, and the entries after that are where the periods end. -/
def Calendar.periodEnds (c : Calendar) (y : Int) : List Int :=
  let year := c.yearBounds y
  match c.subdivision with
  | .calendarMonths day _ =>
      match c.year with
      | .rule (.fixedDate m _ short) =>
          monthsAfter day short (12 * y + (m - 1)) 11 ++ [year.endExclusive]
      | _ => []
  | .weekPattern p _ _ (some s) =>
      (c.stubGrid s y :: weeksFrom (c.stubGrid s y) (middle p)) ++ [year.endExclusive]
  | .weekPattern p _ (some e) none =>
      weeksFrom year.start (if year.length = 371 then addWeek p (e - 1) else p)
  | .weekPattern p _ none none => weeksFrom year.start p
  | .anchored months d rule _ =>
      anchoredEnds (dayBefore c.startsOn.index) d rule year.start months
  | .table b q => ((b.filter fun e => year.start ≤ e).tail).take q.sum

/-- The number of regular periods in every fiscal year. -/
def Calendar.periodCount (c : Calendar) : Nat :=
  match c.subdivision with
  | .calendarMonths .. => 12
  | .weekPattern p .. => p.length
  | .anchored months .. => months.length
  | .table _ q => q.sum

/-- Regular period `k` of year `y`, counted from 1. -/
def Calendar.periodBounds (c : Calendar) (y : Int) (k : Nat) : Option Interval :=
  if k = 0 then none else piece? (c.yearBounds y).start (c.periodEnds y) (k - 1)

/-- Special period `k` of year `y`: periods `n + 1` to `n + special_periods`, each empty and
at the end of the year. -/
def Calendar.specialBounds (c : Calendar) (y : Int) (k : Nat) : Option Interval :=
  if c.periodCount < k ∧ k ≤ c.periodCount + c.specialPeriods.getD 0 then
    some ⟨(c.yearBounds y).endExclusive, (c.yearBounds y).endExclusive⟩
  else none

/-- `k` is a regular period of year `y`, and it holds day `n`. -/
def Calendar.InPeriod (c : Calendar) (y : Int) (k : Nat) (n : Int) : Prop :=
  ∃ i, c.periodBounds y k = some i ∧ i.Contains n

/-- `k` is a week of year `y`, and it holds day `n`. -/
def Calendar.InWeek (c : Calendar) (y k n : Int) : Prop :=
  1 ≤ k ∧ k ≤ weekCount c.startsOn.index (c.yearBounds y) ∧
    (weekBounds c.startsOn.index (c.yearBounds y) k).Contains n

/-! ## Cross-block checks -/

/-- Neither stub period of year `y` is empty or differs from its nominal length by seven
days or more (`STUB_OUT_OF_BOUNDS`).

Reading 4: a stub period that would end before it starts counts as empty. -/
def Calendar.StubOk (c : Calendar) (p : List Nat) (s : StubAnchor) (y : Int) : Prop :=
  let first := c.stubGrid s y - (c.yearBounds y).start
  let last := (c.yearBounds y).endExclusive - (c.stubGrid s y + 7 * ((middle p).sum : Int))
  0 < first ∧ (first - 7 * (p.headD 0 : Int)).natAbs < 7 ∧
    0 < last ∧ (last - 7 * (p.getLastD 0 : Int)).natAbs < 7

/-- Period `n` ends with year `y`, and no period is empty or ends before it starts
(`RULE_CONFLICT`). -/
def Calendar.AnchoredOk (c : Calendar) (y : Int) : Prop :=
  lastCut (c.yearBounds y).start (c.periodEnds y) = (c.yearBounds y).endExclusive ∧
    Incr (c.yearBounds y).start (c.periodEnds y)

/-- How many listed periods the fiscal year `i` holds, counted by the entries from its first
day to its last. The table's last entry starts no period, and it is never before the end of
a year that lies inside the table. -/
def listedIn (b : List Int) (i : Interval) : Nat :=
  ((b.filter fun e => i.start ≤ e).filter fun e => e < i.endExclusive).length

/-- The four rows for a `table` subdivision, in the order of the spec. A year's end is the
next year's first day, or for a table year the day after its last listed year. -/
def Calendar.TableOk (c : Calendar) (b : List Int) (q : List Nat) : Prop :=
  (∃ y, c.Produces y ∧ (c.yearBounds y).start = (tableSpan b).start) ∧
  (∃ y, c.Produces y ∧ ((c.yearBounds y).start = (tableSpan b).endExclusive ∨
    (c.yearBounds y).endExclusive = (tableSpan b).endExclusive)) ∧
  (∀ y, (c.Produces y ∧ (tableSpan b).start < (c.yearBounds y).start ∧
    (c.yearBounds y).start < (tableSpan b).endExclusive) → (c.yearBounds y).start ∈ b) ∧
  (∀ y, (c.Produces y ∧ (tableSpan b).start ≤ (c.yearBounds y).start ∧
    (c.yearBounds y).endExclusive ≤ (tableSpan b).endExclusive) →
      listedIn b (c.yearBounds y) = q.sum)

/-- The stub and anchored checks cover the years that the `year` block produces inside the
supported range. -/
def Calendar.CrossValid (c : Calendar) : Prop :=
  match c.subdivision with
  | .weekPattern p _ _ (some s) =>
      ∀ y, (c.Produces y ∧ InSpan (c.yearBounds y)) → c.StubOk p s y
  | .anchored .. => ∀ y, (c.Produces y ∧ InSpan (c.yearBounds y)) → c.AnchoredOk y
  | .table b q => c.TableOk b q
  | _ => True

/-- The definition passes every check of the `year`, `week` and `subdivision` blocks.
Checks of `naming` are not modelled. -/
def Calendar.Valid (c : Calendar) : Prop := c.BlockValid ∧ c.CrossValid

/-! ## Locating a day -/

/-- The year of the `year` block that holds day `n`. -/
def Calendar.locateYear (c : Calendar) (n : Int) : Option Int :=
  match c.year with
  | .rule block => some ((Definition.mk block c.startsOn).locateYear n)
  | .table [] => none
  | .table (a :: r) => (findPiece n a r).map Int.ofNat

/-- The fiscal year, regular period and week of day `n`, or `none` where the spec says
`OUT_OF_RANGE`. -/
def Calendar.locate (c : Calendar) (n : Int) : Option (Int × Nat × Int) :=
  match c.locateYear n with
  | none => none
  | some y =>
      if c.Supported y then
        (findPiece n (c.yearBounds y).start (c.periodEnds y)).map fun k =>
          (y, k + 1, weekOf c.startsOn.index (c.yearBounds y) n)
      else none

end FiscalModel
