-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-! The conversion from dates to day numbers is right, and bounds that the year
proofs use. -/

namespace FiscalModel

theorem month_cases {m : Int} (h1 : 1 ≤ m) (h2 : m ≤ 12) :
    m = 1 ∨ m = 2 ∨ m = 3 ∨ m = 4 ∨ m = 5 ∨ m = 6 ∨ m = 7 ∨ m = 8 ∨ m = 9 ∨ m = 10 ∨
      m = 11 ∨ m = 12 := by
  omega

theorem daysBeforeYear_succ (y : Int) :
    daysBeforeYear (y + 1) = daysBeforeYear y + (if IsLeap y then 366 else 365) := by
  have e : y + 1 - 1 = y := by omega
  have h4 : (y % 4 = 0 ∧ y / 4 = (y - 1) / 4 + 1) ∨ (y % 4 ≠ 0 ∧ y / 4 = (y - 1) / 4) := by
    omega
  have h100 : (y % 100 = 0 ∧ y / 100 = (y - 1) / 100 + 1) ∨
      (y % 100 ≠ 0 ∧ y / 100 = (y - 1) / 100) := by omega
  have h400 : (y % 400 = 0 ∧ y / 400 = (y - 1) / 400 + 1) ∨
      (y % 400 ≠ 0 ∧ y / 400 = (y - 1) / 400) := by omega
  have a : y % 100 = 0 → y % 4 = 0 := by omega
  have b : y % 400 = 0 → y % 100 = 0 := by omega
  unfold daysBeforeYear IsLeap
  rw [e]
  generalize y / 4 = q4 at *
  generalize y / 100 = q100 at *
  generalize y / 400 = q400 at *
  generalize (y - 1) / 4 = p4 at *
  generalize (y - 1) / 100 = p100 at *
  generalize (y - 1) / 400 = p400 at *
  generalize y % 4 = r4 at *
  generalize y % 100 = r100 at *
  generalize y % 400 = r400 at *
  split <;> omega

theorem daysBeforeMonth_succ (y : Int) {m : Int} (h1 : 1 ≤ m) (h2 : m < 12) :
    daysBeforeMonth y (m + 1) = daysBeforeMonth y m + daysInMonth y m := by
  by_cases hl : IsLeap y <;>
    rcases month_cases h1 (by omega) with
      rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
    simp [daysBeforeMonth, daysInMonth, hl] at h2 ⊢

theorem daysBeforeMonth_december (y : Int) :
    daysBeforeMonth y 12 + daysInMonth y 12 = if IsLeap y then 366 else 365 := by
  by_cases hl : IsLeap y <;> simp [daysBeforeMonth, daysInMonth, hl]

theorem daysInMonth_bounds (y m : Int) : 28 ≤ daysInMonth y m ∧ daysInMonth y m ≤ 31 := by
  unfold daysInMonth
  (repeat' split) <;> omega

theorem daysBeforeMonth_bounds (y m : Int) :
    0 ≤ daysBeforeMonth y m ∧ daysBeforeMonth y m ≤ 335 := by
  unfold daysBeforeMonth
  (repeat' split) <;> omega

/-- The next date of an existing date exists. -/
theorem Date.next_valid (x : Date) (h : x.Valid) : x.next.Valid := by
  obtain ⟨y, m, d⟩ := x
  have h1 := daysInMonth_bounds y (m + 1)
  have h2 := daysInMonth_bounds (y + 1) 1
  simp only [Date.Valid] at h
  simp only [Date.Valid, Date.next]
  split
  · simp only; omega
  · split
    · simp only; omega
    · simp only; omega

/-- Consecutive dates have consecutive day numbers. -/
theorem Date.number_next (x : Date) (h : x.Valid) : x.next.number = x.number + 1 := by
  obtain ⟨y, m, d⟩ := x
  simp only [Date.Valid] at h
  simp only [Date.number, Date.next]
  have hs := daysBeforeYear_succ y
  have hd := daysBeforeMonth_december y
  have h1 : daysBeforeMonth (y + 1) 1 = 0 := by simp [daysBeforeMonth]
  split
  · simp only [dayNumber]; omega
  · split
    · have := daysBeforeMonth_succ y h.1 (by omega)
      simp only [dayNumber]; omega
    · have hm : m = 12 := by omega
      subst hm
      simp only [dayNumber]; omega

/-- 0001-01-01 is day 1. With `Date.number_next` this fixes the number of every later
date. -/
theorem Date.number_day_one : (Date.mk 1 1 1).number = 1 := by decide +kernel

/-! ### Bounds for the year proofs -/

/-- Any date of year `y` is one of its at most 366 days. -/
theorem dayNumber_bounds (y m : Int) {d : Int} (h1 : 1 ≤ d) (h2 : d ≤ 31) :
    daysBeforeYear y + 1 ≤ dayNumber y m d ∧ dayNumber y m d ≤ daysBeforeYear y + 366 := by
  have := daysBeforeMonth_bounds y m
  unfold dayNumber
  omega

/-- Calendar years average 146097 / 400 days, within a fixed error. -/
theorem daysBeforeYear_scale (y : Int) :
    146097 * (y - 1) - 699 ≤ 400 * daysBeforeYear y ∧
      400 * daysBeforeYear y ≤ 146097 * (y - 1) + 396 := by
  unfold daysBeforeYear
  omega

theorem not_leap_twice (y : Int) : ¬ (IsLeap y ∧ IsLeap (y + 1)) := by
  unfold IsLeap
  omega

theorem fixedStart_step (y : Int) {m d : Int} (short : Option ShortMonth)
    (h1 : 1 ≤ m) (h2 : m ≤ 12) (h3 : 1 ≤ d) (h4 : d ≤ 31) :
    fixedStart (y + 1) m d short - fixedStart y m d short = 365 ∨
      fixedStart (y + 1) m d short - fixedStart y m d short = 366 := by
  have hs := daysBeforeYear_succ y
  have hn := not_leap_twice y
  unfold fixedStart dayNumber
  by_cases hl : IsLeap y <;> by_cases hl' : IsLeap (y + 1) <;>
    simp only [hl, hl', and_self, not_true_eq_false, if_true, if_false] at hs hn <;>
    rcases month_cases h1 h2 with
      rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
    rcases short with _ | (_ | _) <;>
    simp [daysBeforeMonth, daysInMonth, hl, hl'] <;>
    (repeat' split) <;> omega

theorem targetDay_step (y : Int) {m : Int} (d : AnchorDay) (h1 : 1 ≤ m) (h2 : m ≤ 12) :
    targetDay (y + 1) m d - targetDay y m d = 365 ∨
      targetDay (y + 1) m d - targetDay y m d = 366 := by
  have hs := daysBeforeYear_succ y
  have hn := not_leap_twice y
  by_cases hl : IsLeap y <;> by_cases hl' : IsLeap (y + 1) <;>
    simp only [hl, hl', and_self, not_true_eq_false, if_true, if_false] at hs hn <;>
    rcases month_cases h1 h2 with
      rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl | rfl <;>
    cases d <;>
    simp [targetDay, dayNumber, daysBeforeMonth, daysInMonth, hl, hl'] <;> omega

theorem fixedStart_bounds (y m : Int) {d : Int} (short : Option ShortMonth)
    (h1 : 1 ≤ d) (h2 : d ≤ 31) :
    daysBeforeYear y + 1 ≤ fixedStart y m d short ∧
      fixedStart y m d short ≤ daysBeforeYear y + 367 := by
  have a := dayNumber_bounds y m h1 h2
  have l := daysInMonth_bounds y m
  have b := dayNumber_bounds y m (d := daysInMonth y m) (by omega) (by omega)
  unfold fixedStart
  (repeat' split) <;> omega

theorem targetDay_bounds (y m : Int) (d : AnchorDay) (h : d.Valid) :
    daysBeforeYear y + 1 ≤ targetDay y m d ∧ targetDay y m d ≤ daysBeforeYear y + 366 := by
  have l := daysInMonth_bounds y m
  cases d with
  | day d =>
    have h' : 1 ≤ d ∧ d ≤ 28 := h
    exact dayNumber_bounds y m h'.1 (by omega)
  | last => exact dayNumber_bounds y m (by omega) (by omega)

end FiscalModel
