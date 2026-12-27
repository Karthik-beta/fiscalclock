-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

/-!
The executable model of `spec/definition-v1.md`: civil dates, `fixed_date` and
`week_based` years, and `contains_start` weeks. "Reading N" marks a place where
the spec leaves something open; `formal/README.md` lists them.
-/

namespace FiscalModel

/-! ## Civil dates

A day is an integer in the proleptic Gregorian calendar. Day 1 is 0001-01-01, so
day 0 is the day before it. Years, months and days of the month are integers too. -/

def IsLeap (y : Int) : Prop := y % 4 = 0 ∧ (y % 100 ≠ 0 ∨ y % 400 = 0)

instance (y : Int) : Decidable (IsLeap y) :=
  inferInstanceAs (Decidable (y % 4 = 0 ∧ (y % 100 ≠ 0 ∨ y % 400 = 0)))

def daysInMonth (y m : Int) : Int :=
  if m = 2 then (if IsLeap y then 29 else 28)
  else if m = 4 ∨ m = 6 ∨ m = 9 ∨ m = 11 then 30
  else 31

/-- Days from 0001-01-01 up to, but not including, 1 January of year `y`. -/
def daysBeforeYear (y : Int) : Int :=
  365 * (y - 1) + (y - 1) / 4 - (y - 1) / 100 + (y - 1) / 400

/-- Days of year `y` before the first day of month `m`. -/
def daysBeforeMonth (y m : Int) : Int :=
  if m = 1 then 0
  else if m = 2 then 31
  else (if IsLeap y then 1 else 0) +
    (if m = 3 then 59
     else if m = 4 then 90
     else if m = 5 then 120
     else if m = 6 then 151
     else if m = 7 then 181
     else if m = 8 then 212
     else if m = 9 then 243
     else if m = 10 then 273
     else if m = 11 then 304
     else 334)

/-- The day number of day `d` of month `m` of year `y`. -/
def dayNumber (y m d : Int) : Int := daysBeforeYear y + daysBeforeMonth y m + d

structure Date where
  year : Int
  month : Int
  day : Int
deriving Repr, DecidableEq

namespace Date

/-- The date exists in the calendar. -/
def Valid (x : Date) : Prop :=
  1 ≤ x.month ∧ x.month ≤ 12 ∧ 1 ≤ x.day ∧ x.day ≤ daysInMonth x.year x.month

instance (x : Date) : Decidable x.Valid :=
  inferInstanceAs (Decidable (_ ∧ _ ∧ _ ∧ _))

/-- The next date in the calendar, by its months and not by day numbers. -/
def next (x : Date) : Date :=
  if x.day < daysInMonth x.year x.month then ⟨x.year, x.month, x.day + 1⟩
  else if x.month < 12 then ⟨x.year, x.month + 1, 1⟩
  else ⟨x.year + 1, 1, 1⟩

def number (x : Date) : Int := dayNumber x.year x.month x.day

end Date

inductive Weekday where
  | monday | tuesday | wednesday | thursday | friday | saturday | sunday
deriving Repr, DecidableEq

/-- Monday is 0 and Sunday is 6. -/
def Weekday.index : Weekday → Int
  | .monday => 0
  | .tuesday => 1
  | .wednesday => 2
  | .thursday => 3
  | .friday => 4
  | .saturday => 5
  | .sunday => 6

/-- The weekday index of a day. Day 1, 0001-01-01, is a Monday. -/
def weekday (n : Int) : Int := (n - 1) % 7

/-! ## Definitions -/

inductive ShortMonth where
  | clamp | next
deriving Repr, DecidableEq

/-- `anchor.edge`: `"end"` or `"start"`. -/
inductive Edge where
  | yearEnd | yearStart
deriving Repr, DecidableEq

inductive AnchorDay where
  | day (d : Int)
  | last
deriving Repr, DecidableEq

inductive AnchorRule where
  | last | first | nearest
deriving Repr, DecidableEq

inductive YearBlock where
  | fixedDate (month day : Int) (shortMonth : Option ShortMonth)
  | weekBased (edge : Edge) (month : Int) (day : AnchorDay) (rule : AnchorRule)
deriving Repr, DecidableEq

/-- A stage 1 definition: the `year` block and `week.starts_on`. The only value of
`week.numbering`, `"contains_start"`, is what `weekBounds` below implements. -/
structure Definition where
  year : YearBlock
  startsOn : Weekday
deriving Repr, DecidableEq

def AnchorDay.Valid : AnchorDay → Prop
  | .day d => 1 ≤ d ∧ d ≤ 28
  | .last => True

instance : (d : AnchorDay) → Decidable d.Valid
  | .day d => inferInstanceAs (Decidable (1 ≤ d ∧ d ≤ 28))
  | .last => inferInstanceAs (Decidable True)

/-- The field ranges of the spec, and `short_month` present exactly when
`start.day` is 29 or more. -/
def YearBlock.Valid : YearBlock → Prop
  | .fixedDate m d short =>
      1 ≤ m ∧ m ≤ 12 ∧ 1 ≤ d ∧ d ≤ 31 ∧ (29 ≤ d ↔ short.isSome = true)
  | .weekBased _ m d _ => 1 ≤ m ∧ m ≤ 12 ∧ d.Valid

instance : (y : YearBlock) → Decidable y.Valid
  | .fixedDate m d short =>
      inferInstanceAs (Decidable (1 ≤ m ∧ m ≤ 12 ∧ 1 ≤ d ∧ d ≤ 31 ∧ (29 ≤ d ↔ short.isSome = true)))
  | .weekBased _ m d _ => inferInstanceAs (Decidable (1 ≤ m ∧ m ≤ 12 ∧ d.Valid))

def Definition.Valid (c : Definition) : Prop := c.year.Valid

instance (c : Definition) : Decidable c.Valid := inferInstanceAs (Decidable c.year.Valid)

/-! ## Fiscal years -/

/-- A half-open interval of days. -/
structure Interval where
  start : Int
  endExclusive : Int
deriving Repr, DecidableEq

def Interval.Contains (i : Interval) (n : Int) : Prop := i.start ≤ n ∧ n < i.endExclusive

instance (i : Interval) (n : Int) : Decidable (i.Contains n) :=
  inferInstanceAs (Decidable (_ ∧ _))

def Interval.length (i : Interval) : Int := i.endExclusive - i.start

/-- First day of the `fixed_date` fiscal year that starts in calendar year `y`.
"The first day of the following month" is the day after the month's last day
(`Date.number_next`). A valid definition never reaches a missing day without a
`short_month`; the model then clamps. -/
def fixedStart (y m d : Int) (short : Option ShortMonth) : Int :=
  if d ≤ daysInMonth y m then dayNumber y m d
  else match short with
    | some .next => dayNumber y m (daysInMonth y m) + 1
    | _ => dayNumber y m (daysInMonth y m)

/-- The target date `(y, anchor.month, anchor.day)`. -/
def targetDay (y m : Int) : AnchorDay → Int
  | .day d => dayNumber y m d
  | .last => dayNumber y m (daysInMonth y m)

/-- The day with weekday `w` that `anchor.rule` picks for the target day `t`.
`boundary_spec` states each rule in the words of the spec. -/
def boundary (w t : Int) : AnchorRule → Int
  | .last => t - (weekday t - w) % 7
  | .first => t + (w - weekday t) % 7
  | .nearest =>
      if (weekday t - w) % 7 ≤ 3 then t - (weekday t - w) % 7
      else t + (w - weekday t) % 7

/-- The day before `week.starts_on`: the qualifying weekday for `edge: "end"`. -/
def dayBefore (w : Int) : Int := (w - 1) % 7

/-- The fiscal year of calendar year `y`: the one that starts in `y` for
`fixed_date`, the one with anchor year `y` for `week_based`.

Reading 1: the spec says "each calendar year" without a lower limit. Here `y` is any
integer, with year 0 before year 1, because the first supported fiscal year can have
its first boundary computed from a target date in December of year 0. -/
def Definition.yearBounds (c : Definition) (y : Int) : Interval :=
  match c.year with
  | .fixedDate m d short => ⟨fixedStart y m d short, fixedStart (y + 1) m d short⟩
  | .weekBased .yearEnd m d rule =>
      ⟨boundary (dayBefore c.startsOn.index) (targetDay (y - 1) m d) rule + 1,
       boundary (dayBefore c.startsOn.index) (targetDay y m d) rule + 1⟩
  | .weekBased .yearStart m d rule =>
      ⟨boundary c.startsOn.index (targetDay y m d) rule,
       boundary c.startsOn.index (targetDay (y + 1) m d) rule⟩

/-- The fiscal year lies wholly between 0001-01-02 and 9999-12-30.

Reading 2: both dates are included, so the year's last day may be 9999-12-30. -/
def Definition.Supported (c : Definition) (y : Int) : Prop :=
  dayNumber 1 1 2 ≤ (c.yearBounds y).start ∧
    (c.yearBounds y).endExclusive - 1 ≤ dayNumber 9999 12 30

instance (c : Definition) (y : Int) : Decidable (c.Supported y) :=
  inferInstanceAs (Decidable (_ ∧ _))

/-- The day is in a supported fiscal year of the calendar. -/
def Definition.SupportedDay (c : Definition) (n : Int) : Prop :=
  ∃ y, c.Supported y ∧ (c.yearBounds y).Contains n

/-! ## Weeks

These take any fiscal year as an interval, and the index `s` of `week.starts_on`. -/

/-- The first `starts_on` day after the year's first day. -/
def secondWeekStart (s : Int) (i : Interval) : Int :=
  i.start + 1 + (s - weekday (i.start + 1)) % 7

/-- Week `k` of a fiscal year: week 1 starts with the year, later weeks start on
`starts_on` and have 7 days, and the last week ends with the year.

Reading 3: "week 1 runs to the day before the first `starts_on` day" would leave a
year of fewer than 7 days if that day falls outside it. The model cuts week 1 at the
year's end too. Only a table year can be that short. -/
def weekBounds (s : Int) (i : Interval) (k : Int) : Interval :=
  ⟨if k = 1 then i.start else secondWeekStart s i + 7 * (k - 2),
   min (secondWeekStart s i + 7 * (k - 1)) i.endExclusive⟩

def weekCount (s : Int) (i : Interval) : Int :=
  1 + (i.endExclusive - secondWeekStart s i + 6) / 7

/-- The number of the week that holds day `n` of the year. -/
def weekOf (s : Int) (i : Interval) (n : Int) : Int :=
  if n < secondWeekStart s i then 1 else 2 + (n - secondWeekStart s i) / 7

/-- `k` is the number of a week of fiscal year `y`, and that week holds day `n`. -/
def Definition.InWeek (c : Definition) (y k n : Int) : Prop :=
  1 ≤ k ∧ k ≤ weekCount c.startsOn.index (c.yearBounds y) ∧
    (weekBounds c.startsOn.index (c.yearBounds y) k).Contains n

/-! ## Locating a day -/

/-- The fiscal year that holds day `n`. 400 years have 146097 days, so the quotient is
close to the calendar year; `locateYear_contains` proves that five years suffice. -/
def Definition.locateYear (c : Definition) (n : Int) : Int :=
  let g := 400 * n / 146097
  if n < (c.yearBounds g).start then g - 1
  else if n < (c.yearBounds (g + 1)).start then g
  else if n < (c.yearBounds (g + 2)).start then g + 1
  else if n < (c.yearBounds (g + 3)).start then g + 2
  else g + 3

/-- The fiscal year and week of day `n`, or `none` where the spec says `OUT_OF_RANGE`. -/
def Definition.locate (c : Definition) (n : Int) : Option (Int × Int) :=
  if c.Supported (c.locateYear n) then
    some (c.locateYear n, weekOf c.startsOn.index (c.yearBounds (c.locateYear n)) n)
  else none

end FiscalModel
