-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-! Weeks of any non-empty fiscal year, given as an interval. -/

namespace FiscalModel

/-- `secondWeekStart` is the first `starts_on` day after the year's first day. -/
theorem secondWeekStart_spec {s : Int} (i : Interval) (h1 : 0 ≤ s) (h2 : s < 7) :
    weekday (secondWeekStart s i) = s ∧ i.start < secondWeekStart s i ∧
      ∀ x, i.start < x → weekday x = s → secondWeekStart s i ≤ x := by
  simp only [secondWeekStart, weekday]
  refine ⟨by omega, by omega, ?_⟩
  intros
  omega

theorem secondWeekStart_near (s : Int) (i : Interval) :
    i.start < secondWeekStart s i ∧ secondWeekStart s i ≤ i.start + 7 := by
  unfold secondWeekStart
  omega

/-- Every week is non-empty and inside the year. -/
theorem week_within (s : Int) (i : Interval) (h : i.start < i.endExclusive) {k : Int}
    (h1 : 1 ≤ k) (h2 : k ≤ weekCount s i) :
    i.start ≤ (weekBounds s i k).start ∧
      (weekBounds s i k).start < (weekBounds s i k).endExclusive ∧
      (weekBounds s i k).endExclusive ≤ i.endExclusive := by
  have := secondWeekStart_near s i
  simp only [weekCount, weekBounds] at *
  generalize secondWeekStart s i = f at *
  split <;> omega

theorem weekOf_spec (s : Int) (i : Interval) {n : Int} (h : i.Contains n) :
    1 ≤ weekOf s i n ∧ weekOf s i n ≤ weekCount s i ∧
      (weekBounds s i (weekOf s i n)).Contains n := by
  have := secondWeekStart_near s i
  simp only [weekCount, weekBounds, weekOf, Interval.Contains] at *
  generalize secondWeekStart s i = f at *
  (repeat' split) <;> omega

theorem week_unique (s : Int) (i : Interval) {n j k : Int} (hj : 1 ≤ j) (hk : 1 ≤ k)
    (h : (weekBounds s i j).Contains n) (h' : (weekBounds s i k).Contains n) : j = k := by
  have := secondWeekStart_near s i
  simp only [weekBounds, Interval.Contains] at *
  generalize secondWeekStart s i = f at *
  by_cases a : j = 1 <;> by_cases b : k = 1 <;>
    simp only [a, b, if_true, if_false] at h h' ⊢ <;> omega

/-- A year of whole weeks that starts on `starts_on` has only 7-day weeks. -/
theorem whole_weeks {s : Int} (i : Interval) (hs : weekday i.start = s)
    (hl : i.length = 364 ∨ i.length = 371) :
    weekCount s i * 7 = i.length ∧
      ∀ k, 1 ≤ k → k ≤ weekCount s i → (weekBounds s i k).length = 7 := by
  have hf : secondWeekStart s i = i.start + 7 := by
    unfold weekday at hs
    unfold secondWeekStart weekday
    omega
  simp only [weekCount, weekBounds, Interval.length, hf] at *
  refine ⟨by omega, ?_⟩
  intro k h1 h2
  split <;> omega

end FiscalModel
