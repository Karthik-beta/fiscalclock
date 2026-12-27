-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-! The model computed on published dates. These are checks of single cases, not
general theorems. -/

namespace FiscalModel

-- https://docs.python.org/3/library/datetime.html#datetime.date.weekday gives
-- 4 December 2002 as weekday 2, a Wednesday, counting from Monday as 0.
example : weekday (dayNumber 2002 12 4) = 2 := by decide +kernel

/-- The NRF 4-5-4 anchor in `spec/definition-v1.md`: the Saturday nearest 31 January. -/
def nrf : Definition := ⟨.weekBased .yearEnd 1 .last .nearest, .sunday⟩

example : nrf.Valid := by decide +kernel

-- NRF fiscal years 2006, 2012, 2017 and 2023 have 53 weeks
-- (https://nrf.com/resources/4-5-4-calendar). Their anchor year is the next one.
example : ∀ y ∈ [2007, 2013, 2018, 2024],
    weekCount Weekday.sunday.index (nrf.yearBounds y) = 53 := by decide +kernel

/-- The Apple anchor in `spec/definition-v1.md`: the last Saturday of September. -/
def apple : Definition := ⟨.weekBased .yearEnd 9 .last .last, .sunday⟩

-- Apple's first quarter of fiscal 2024 ended on 30 December 2023, on the last day of
-- week 13 (the Form 10-Q that `spec/definition-v1.md` links to).
example : apple.locate (dayNumber 2023 12 30) = some (2024, 13) := by decide +kernel
example : apple.locate (dayNumber 2023 12 31) = some (2024, 14) := by decide +kernel

-- `clamp` and `next` for a year that starts on 29 February.
example : fixedStart 2023 2 29 (some .clamp) = dayNumber 2023 2 28 := by decide +kernel
example : fixedStart 2023 2 29 (some .next) = dayNumber 2023 3 1 := by decide +kernel
example : fixedStart 2024 2 29 (some .next) = dayNumber 2024 2 29 := by decide +kernel

-- `short_month` is required from day 29 and refused before it.
example : ¬ (Definition.mk (.fixedDate 2 29 none) .monday).Valid := by decide +kernel
example : ¬ (Definition.mk (.fixedDate 2 28 (some .clamp)) .monday).Valid := by decide +kernel

-- A calendar year from 1 January: the partly covered years at both ends are out of range.
def january : Definition := ⟨.fixedDate 1 1 none, .monday⟩

example : january.locate (dayNumber 1 12 31) = none := by decide +kernel
example : january.locate (dayNumber 2 1 1) = some (2, 1) := by decide +kernel
example : january.locate (dayNumber 9999 1 1) = none := by decide +kernel

end FiscalModel
