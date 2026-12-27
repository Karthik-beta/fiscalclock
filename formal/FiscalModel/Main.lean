-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Dates
import FiscalModel.Weekdays
import FiscalModel.Weeks

/-! The main theorems. -/

namespace FiscalModel

/-! ## Fiscal years follow one another -/

theorem year_adjacent (c : Definition) (y : Int) :
    (c.yearBounds y).endExclusive = (c.yearBounds (y + 1)).start := by
  obtain ⟨year, s⟩ := c
  cases year with
  | fixedDate m d short => rfl
  | weekBased edge m d rule =>
    have e : y + 1 - 1 = y := by omega
    cases edge
    · simp only [Definition.yearBounds, e]
    · rfl

/-- A `fixed_date` year has 365 or 366 days. -/
theorem fixedDate_year_length (c : Definition) (h : c.Valid) {m d : Int}
    {short : Option ShortMonth} (hy : c.year = .fixedDate m d short) (y : Int) :
    (c.yearBounds y).length = 365 ∨ (c.yearBounds y).length = 366 := by
  simp only [Definition.Valid, hy, YearBlock.Valid] at h
  simp only [Definition.yearBounds, hy, Interval.length]
  exact fixedStart_step y short h.1 h.2.1 h.2.2.1 h.2.2.2.1

/-- A `week_based` year has 364 or 371 days. -/
theorem weekBased_year_length (c : Definition) (h : c.Valid) {edge : Edge} {m : Int}
    {d : AnchorDay} {rule : AnchorRule} (hy : c.year = .weekBased edge m d rule) (y : Int) :
    (c.yearBounds y).length = 364 ∨ (c.yearBounds y).length = 371 := by
  simp only [Definition.Valid, hy, YearBlock.Valid] at h
  have hs := c.startsOn.index_bounds
  have hb := dayBefore_bounds c.startsOn.index
  cases edge
  · have t := targetDay_step (y - 1) d h.1 h.2.1
    have e : y - 1 + 1 = y := by omega
    rw [e] at t
    have := boundary_step rule hb.1 hb.2 t
    simp only [Definition.yearBounds, hy, Interval.length]
    omega
  · have := boundary_step rule hs.1 hs.2 (targetDay_step y d h.1 h.2.1)
    simp only [Definition.yearBounds, hy, Interval.length]
    omega

theorem weekBased_year_start (c : Definition) {edge : Edge} {m : Int} {d : AnchorDay}
    {rule : AnchorRule} (hy : c.year = .weekBased edge m d rule) (y : Int) :
    weekday (c.yearBounds y).start = c.startsOn.index := by
  have hs := c.startsOn.index_bounds
  have hb := dayBefore_bounds c.startsOn.index
  cases edge
  · have := boundary_weekday (targetDay (y - 1) m d) rule hb.1 hb.2
    simp only [Definition.yearBounds, hy]
    unfold weekday at this ⊢
    unfold dayBefore at this ⊢
    omega
  · have := boundary_weekday (targetDay y m d) rule hs.1 hs.2
    simp only [Definition.yearBounds, hy]
    exact this

/-- A `week_based` year has 52 or 53 weeks, each of 7 days. -/
theorem weekBased_whole_weeks (c : Definition) (h : c.Valid) {edge : Edge} {m : Int}
    {d : AnchorDay} {rule : AnchorRule} (hy : c.year = .weekBased edge m d rule) (y : Int) :
    (weekCount c.startsOn.index (c.yearBounds y) = 52 ∨
      weekCount c.startsOn.index (c.yearBounds y) = 53) ∧
    ∀ k, 1 ≤ k → k ≤ weekCount c.startsOn.index (c.yearBounds y) →
      (weekBounds c.startsOn.index (c.yearBounds y) k).length = 7 := by
  have hl := weekBased_year_length c h hy y
  have hw := whole_weeks (c.yearBounds y) (weekBased_year_start c hy y) hl
  exact ⟨by omega, hw.2⟩

theorem year_nonempty (c : Definition) (h : c.Valid) (y : Int) :
    (c.yearBounds y).start < (c.yearBounds y).endExclusive := by
  cases hy : c.year with
  | fixedDate m d short =>
    have := fixedDate_year_length c h hy y
    unfold Interval.length at this
    omega
  | weekBased edge m d rule =>
    have := weekBased_year_length c h hy y
    unfold Interval.length at this
    omega

theorem year_start_mono (c : Definition) (h : c.Valid) (y : Int) (j : Nat) :
    (c.yearBounds y).start ≤ (c.yearBounds (y + j)).start := by
  induction j with
  | zero => simp
  | succ j ih =>
    have a := year_nonempty c h (y + j)
    have b := year_adjacent c (y + j)
    have e : y + ((j + 1 : Nat) : Int) = y + j + 1 := by omega
    rw [e]
    omega

theorem year_unique (c : Definition) (h : c.Valid) {n y z : Int}
    (hy : (c.yearBounds y).Contains n) (hz : (c.yearBounds z).Contains n) : y = z := by
  have key : ∀ a b : Int, (c.yearBounds a).Contains n → (c.yearBounds b).Contains n →
      ¬ a < b := by
    intro a b ha hb hab
    have m := year_start_mono c h (a + 1) (b - a - 1).toNat
    have e : a + 1 + ((b - a - 1).toNat : Int) = b := by omega
    rw [e] at m
    have := year_adjacent c a
    unfold Interval.Contains at ha hb
    omega
  have := key y z hy hz
  have := key z y hz hy
  omega

/-! ## Finding the year of a day -/

theorem year_start_scale (c : Definition) (h : c.Valid) (y : Int) :
    146097 * (y - 2) - 3000 ≤ 400 * (c.yearBounds y).start ∧
      400 * (c.yearBounds y).start ≤ 146097 * y + 3500 := by
  have p := daysBeforeYear_scale y
  have q := daysBeforeYear_scale (y - 1)
  cases hy : c.year with
  | fixedDate m d short =>
    simp only [Definition.Valid, hy, YearBlock.Valid] at h
    have := fixedStart_bounds y m short h.2.2.1 h.2.2.2.1
    simp only [Definition.yearBounds, hy]
    omega
  | weekBased edge m d rule =>
    simp only [Definition.Valid, hy, YearBlock.Valid] at h
    have r := slack_bounds rule
    cases edge
    · have a := targetDay_bounds (y - 1) m d h.2.2
      have b := boundary_near (dayBefore c.startsOn.index) (targetDay (y - 1) m d) rule
      simp only [Definition.yearBounds, hy]
      omega
    · have a := targetDay_bounds y m d h.2.2
      have b := boundary_near c.startsOn.index (targetDay y m d) rule
      simp only [Definition.yearBounds, hy]
      omega

/-- The year that `locateYear` returns holds the day, for every day there is. -/
theorem locateYear_contains (c : Definition) (h : c.Valid) (n : Int) :
    (c.yearBounds (c.locateYear n)).Contains n := by
  have g1 : 146097 * (400 * n / 146097) ≤ 400 * n := by omega
  have g2 : 400 * n < 146097 * (400 * n / 146097) + 146097 := by omega
  simp only [Definition.locateYear]
  generalize 400 * n / 146097 = g at *
  have lo := (year_start_scale c h (g - 1)).2
  have hi := (year_start_scale c h (g + 4)).1
  have a0 := year_adjacent c (g - 1)
  have a1 := year_adjacent c g
  have a2 := year_adjacent c (g + 1)
  have a3 := year_adjacent c (g + 2)
  have a4 := year_adjacent c (g + 3)
  have e0 : g - 1 + 1 = g := by omega
  have e2 : g + 1 + 1 = g + 2 := by omega
  have e3 : g + 2 + 1 = g + 3 := by omega
  have e4 : g + 3 + 1 = g + 4 := by omega
  rw [e0] at a0
  rw [e2] at a2
  rw [e3] at a3
  rw [e4] at a4
  unfold Interval.Contains
  (repeat' split) <;> omega

/-! ## Every day is in one fiscal year and one week -/

/-- For a valid definition, every day is in exactly one fiscal year and in exactly one
week of that year. -/
theorem exactly_one_year_and_week (c : Definition) (h : c.Valid) (n : Int) :
    ∃ y, (c.yearBounds y).Contains n ∧
      (∀ y', (c.yearBounds y').Contains n → y' = y) ∧
      ∃ k, c.InWeek y k n ∧ ∀ k', c.InWeek y k' n → k' = k := by
  have hy := locateYear_contains c h n
  refine ⟨c.locateYear n, hy, fun y' hy' => year_unique c h hy' hy, ?_⟩
  exact ⟨_, weekOf_spec c.startsOn.index _ hy, fun k' hk' =>
    week_unique _ _ hk'.1 (weekOf_spec c.startsOn.index _ hy).1 hk'.2.2
      (weekOf_spec c.startsOn.index _ hy).2.2⟩

/-- The same for the days the spec supports, whose fiscal year is then a supported one. -/
theorem supported_day_in_exactly_one_year_and_week (c : Definition) (h : c.Valid) (n : Int)
    (hn : c.SupportedDay n) :
    ∃ y, c.Supported y ∧ (c.yearBounds y).Contains n ∧
      (∀ y', (c.yearBounds y').Contains n → y' = y) ∧
      ∃ k, c.InWeek y k n ∧ ∀ k', c.InWeek y k' n → k' = k := by
  obtain ⟨z, hz, hzn⟩ := hn
  obtain ⟨y, hy, hu, hk⟩ := exactly_one_year_and_week c h n
  have e := hu z hzn
  subst e
  exact ⟨z, hz, hy, hu, hk⟩

/-- `locate` returns year `y` and week `k` exactly when `y` is a supported fiscal year that
holds the day and `k` is a week of `y` that holds it. -/
theorem locate_eq_some_iff (c : Definition) (h : c.Valid) (n y k : Int) :
    c.locate n = some (y, k) ↔
      c.Supported y ∧ (c.yearBounds y).Contains n ∧ c.InWeek y k n := by
  have hc := locateYear_contains c h n
  have hw := weekOf_spec c.startsOn.index _ hc
  unfold Definition.locate
  constructor
  · intro e
    split at e
    · rename_i hs
      injection e with e
      injection e with e1 e2
      subst e1
      subst e2
      exact ⟨hs, hc, hw⟩
    · contradiction
  · intro ⟨hs, hy, hk⟩
    have e := year_unique c h hy hc
    subst e
    have e := week_unique _ _ hk.1 hw.1 hk.2.2 hw.2.2
    subst e
    exact ite_eq_left hs

/-- `locate` returns nothing exactly for the days in no supported fiscal year. -/
theorem locate_eq_none_iff (c : Definition) (h : c.Valid) (n : Int) :
    c.locate n = none ↔ ¬ c.SupportedDay n := by
  have hc := locateYear_contains c h n
  unfold Definition.locate
  constructor
  · intro e ⟨z, hz, hzn⟩
    have := year_unique c h hzn hc
    subst this
    rw [ite_eq_left hz] at e
    contradiction
  · intro hn
    exact ite_eq_right fun hs => hn ⟨_, hs, hc⟩

end FiscalModel
