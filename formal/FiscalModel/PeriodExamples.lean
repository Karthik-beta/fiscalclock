-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Decide

/-! Stage 2 computed on published dates. These are checks of single cases, run by Lean's
evaluator (`#guard`). They are not proofs, and no theorem uses them. -/

namespace FiscalModel

/-- The first day of each period of a year, and the day after its last day. -/
def Calendar.cuts (c : Calendar) (y : Int) : List Int :=
  (c.yearBounds y).start :: c.periodEnds y

-- Vishay's quarter ends for 2024 to 2026, from its 10-Qs
-- (conformance/vectors/cited/vishay-10q-quarter-ends.json).
def vishay : Calendar :=
  ⟨.rule (.fixedDate 1 1 none), .sunday,
    .weekPattern [13, 13, 13, 13] [1, 1, 1, 1] none (some ⟨4, .day 1, .nearest⟩), none⟩

#guard vishay.Valid
#guard vishay.cuts 2024 = [dayNumber 2024 1 1, dayNumber 2024 3 31, dayNumber 2024 6 30,
  dayNumber 2024 9 29, dayNumber 2025 1 1]
#guard vishay.cuts 2025 = [dayNumber 2025 1 1, dayNumber 2025 3 30, dayNumber 2025 6 29,
  dayNumber 2025 9 28, dayNumber 2026 1 1]
#guard vishay.cuts 2026 = [dayNumber 2026 1 1, dayNumber 2026 4 5, dayNumber 2026 7 5,
  dayNumber 2026 10 4, dayNumber 2027 1 1]
-- Nominal lengths that the stub periods cannot be close to.
#guard ¬ Calendar.Valid ⟨.rule (.fixedDate 1 1 none), .sunday,
  .weekPattern [11, 13, 13, 15] [1, 1, 1, 1] none (some ⟨4, .day 1, .nearest⟩), none⟩

-- The broadcast calendar in spec/definition-v1.md: months end on the last Sunday.
def broadcast : Calendar :=
  ⟨.rule (.weekBased .yearEnd 12 .last .last), .monday,
    .anchored [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] .last .last [3, 3, 3, 3], none⟩

#guard broadcast.Valid
#guard broadcast.locate (dayNumber 2024 1 28) = some (2024, 1, 4)
#guard broadcast.locate (dayNumber 2024 1 29) = some (2024, 2, 5)

-- Care.com's year rule and quarter rule disagree in some years
-- (conformance/vectors/cited/care-com-10q-rule-conflict.json).
#guard ¬ Calendar.Valid ⟨.rule (.weekBased .yearEnd 12 .last .last), .sunday,
  .anchored [3, 6, 9, 12] .last .nearest [1, 1, 1, 1], none⟩

-- The NRF 4-5-4 calendar: the extra week of fiscal 2023 is the last week of period 12.
def nrfPeriods : Calendar :=
  ⟨.rule (.weekBased .yearEnd 1 .last .nearest), .sunday,
    .weekPattern [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4] [3, 3, 3, 3] (some 12) none, some 1⟩

#guard nrfPeriods.Valid
#guard nrfPeriods.locate (dayNumber 2024 2 3) = some (2024, 12, 53)
#guard nrfPeriods.locate (dayNumber 2024 2 4) = some (2025, 1, 1)
#guard nrfPeriods.specialBounds 2024 13 = some ⟨dayNumber 2024 2 4, dayNumber 2024 2 4⟩

-- Illustrative: fiscal months from the 31st, with each policy.
def months31 (short : ShortMonth) : Calendar :=
  ⟨.rule (.fixedDate 1 31 (some short)), .monday, .calendarMonths 31 [3, 3, 3, 3], none⟩

#guard (months31 .clamp).Valid
#guard ((months31 .clamp).cuts 2023).take 3 =
  [dayNumber 2023 1 31, dayNumber 2023 2 28, dayNumber 2023 3 31]
#guard ((months31 .next).cuts 2023).take 3 =
  [dayNumber 2023 1 31, dayNumber 2023 3 1, dayNumber 2023 3 31]

-- Illustrative: two table years of two periods each, the second only three days long.
def tables (days : List Int) : Calendar :=
  ⟨.table [1000, 1100, 1103], .monday, .table days [1, 1], none⟩

#guard (tables [1000, 1050, 1100, 1102, 1103]).Valid
#guard (tables [1000, 1050, 1100, 1102, 1103]).locate 1102 = some (1, 2, 1)
#guard (tables [1000, 1050, 1100, 1102, 1103]).locate 1103 = none
#guard (tables [1000, 1050, 1100, 1102, 1103]).locate 999 = none
-- The subdivision covers the first year only, so the second is not a year of the calendar.
#guard (tables [1000, 1050, 1100]).Valid
#guard (tables [1000, 1050, 1100]).locate 1101 = none
-- A year start that is not listed, a table that ends inside a year, and too many periods.
#guard ¬ (tables [1000, 1050, 1101, 1102, 1103]).Valid
#guard ¬ (tables [1000, 1050, 1100, 1102]).Valid
#guard ¬ (tables [1000, 1050, 1060, 1100, 1103]).Valid

-- Illustrative: a table subdivision of a calendar year limits the calendar to 2024.
def table2024 : Calendar :=
  ⟨.rule (.fixedDate 1 1 none), .monday,
    .table [dayNumber 2024 1 1, dayNumber 2024 6 1, dayNumber 2025 1 1] [1, 1], none⟩

#guard table2024.Valid
#guard table2024.locate (dayNumber 2024 6 1) = some (2024, 2, 23)
#guard table2024.locate (dayNumber 2025 1 1) = none

end FiscalModel
