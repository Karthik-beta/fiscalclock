-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Main
import FiscalModel.Periods

/-! Month starts, target dates and whole-week periods. -/

namespace FiscalModel

/-! ### Fiscal months -/

theorem fixedStart_in_month (y m : Int) {d : Int} (short : Option ShortMonth) :
    (d ≤ daysInMonth y m ∧ fixedStart y m d short = dayNumber y m 1 + (d - 1)) ∨
      (daysInMonth y m < d ∧
        (fixedStart y m d short = dayNumber y m 1 + daysInMonth y m - 1 ∨
          fixedStart y m d short = dayNumber y m 1 + daysInMonth y m)) := by
  unfold fixedStart dayNumber
  (repeat' split) <;> omega

/-- Month `t + 1` starts the day after the last day of month `t`. -/
theorem first_of_next_month (t : Int) :
    dayNumber ((t + 1) / 12) ((t + 1) % 12 + 1) 1 =
      dayNumber (t / 12) (t % 12 + 1) 1 + daysInMonth (t / 12) (t % 12 + 1) := by
  by_cases h : t % 12 < 11
  · have e1 : (t + 1) / 12 = t / 12 := by omega
    have e2 : (t + 1) % 12 = t % 12 + 1 := by omega
    have := daysBeforeMonth_succ (t / 12) (m := t % 12 + 1) (by omega) (by omega)
    rw [e1, e2]
    unfold dayNumber
    omega
  · have e1 : (t + 1) / 12 = t / 12 + 1 := by omega
    have e2 : (t + 1) % 12 + 1 = 1 := by omega
    have e3 : t % 12 + 1 = 12 := by omega
    have a := daysBeforeYear_succ (t / 12)
    have b := daysBeforeMonth_december (t / 12)
    have c : daysBeforeMonth (t / 12 + 1) 1 = 0 := by simp [daysBeforeMonth]
    rw [e1, e2, e3]
    unfold dayNumber
    omega

theorem monthStart_lt {d : Int} (short : Option ShortMonth) (h : 1 ≤ d) (t : Int) :
    monthStart d short t < monthStart d short (t + 1) := by
  have a := fixedStart_in_month (t / 12) (t % 12 + 1) (d := d) short
  have b := fixedStart_in_month ((t + 1) / 12) ((t + 1) % 12 + 1) (d := d) short
  have c := first_of_next_month t
  have l := daysInMonth_bounds (t / 12) (t % 12 + 1)
  have l' := daysInMonth_bounds ((t + 1) / 12) ((t + 1) % 12 + 1)
  unfold monthStart
  omega

theorem monthsAfter_spec {d : Int} (short : Option ShortMonth) (h : 1 ≤ d) (t : Int) (j : Nat) :
    Incr (monthStart d short t) (monthsAfter d short t j) ∧
      lastCut (monthStart d short t) (monthsAfter d short t j) = monthStart d short (t + j) ∧
      (monthsAfter d short t j).length = j := by
  induction j generalizing t with
  | zero => simp [monthsAfter, Incr, lastCut]
  | succ j ih =>
    obtain ⟨i1, i2, i3⟩ := ih (t + 1)
    have e : t + ((j + 1 : Nat) : Int) = t + 1 + j := by omega
    rw [e]
    simp only [monthsAfter, Incr, lastCut, List.length_cons]
    exact ⟨⟨monthStart_lt short h t, i1⟩, i2, by omega⟩

/-! ### Periods of whole weeks -/

theorem weeksFrom_spec (a : Int) (ws : List Nat) (h : ∀ w ∈ ws, 1 ≤ w) :
    Incr a (weeksFrom a ws) ∧ lastCut a (weeksFrom a ws) = a + 7 * (ws.sum : Int) ∧
      (weeksFrom a ws).length = ws.length := by
  induction ws generalizing a with
  | nil => simp [weeksFrom, Incr, lastCut]
  | cons w ws ih =>
    have hw := h w (by simp)
    obtain ⟨i1, i2, i3⟩ :=
      ih (a + 7 * (w : Int)) (fun x hx => h x (List.mem_cons_of_mem _ hx))
    simp only [weeksFrom, Incr, lastCut, List.length_cons, List.sum_cons]
    exact ⟨⟨by omega, i1⟩, by omega, by omega⟩

theorem addWeek_spec (ws : List Nat) (k : Nat) (hk : k < ws.length) (h : ∀ w ∈ ws, 1 ≤ w) :
    (addWeek ws k).sum = ws.sum + 1 ∧ (addWeek ws k).length = ws.length ∧
      ∀ w ∈ addWeek ws k, 1 ≤ w := by
  induction ws generalizing k with
  | nil => simp at hk
  | cons w ws ih =>
    have hw := h w (by simp)
    have ht : ∀ x ∈ ws, 1 ≤ x := fun x hx => h x (List.mem_cons_of_mem _ hx)
    cases k with
    | zero =>
      simp only [addWeek, List.sum_cons, List.length_cons]
      refine ⟨by omega, by trivial, ?_⟩
      intro x hx
      rcases List.mem_cons.1 hx with e | hx
      · omega
      · exact ht x hx
    | succ k =>
      simp only [List.length_cons] at hk
      obtain ⟨i1, i2, i3⟩ := ih k (by omega) ht
      simp only [addWeek, List.sum_cons, List.length_cons]
      refine ⟨by omega, by omega, ?_⟩
      intro x hx
      rcases List.mem_cons.1 hx with e | hx
      · omega
      · exact i3 x hx

/-! ### Target dates -/

theorem le_of_steps (f : Int → Int) (h : ∀ y, f y ≤ f (y + 1)) {a b : Int} (hab : a ≤ b) :
    f a ≤ f b := by
  have key : ∀ j : Nat, f a ≤ f (a + j) := by
    intro j
    induction j with
    | zero => simp
    | succ j ih =>
      have := h (a + j)
      have e : a + ((j + 1 : Nat) : Int) = a + j + 1 := by omega
      rw [e]
      omega
  have := key (b - a).toNat
  have e : a + ((b - a).toNat : Int) = b := by omega
  rwa [e] at this

/-- `firstTarget` is the first day on or after `n` that is the wanted day of the wanted
month in some calendar year. -/
theorem firstTarget_spec {m : Int} (d : AnchorDay) (n : Int) (h1 : 1 ≤ m) (h2 : m ≤ 12)
    (hd : d.Valid) :
    n ≤ firstTarget m d n ∧ (∃ y, firstTarget m d n = targetDay y m d) ∧
      ∀ y, n ≤ targetDay y m d → firstTarget m d n ≤ targetDay y m d := by
  have mono : ∀ {a b : Int}, a ≤ b → targetDay a m d ≤ targetDay b m d :=
    fun hab => le_of_steps (fun y => targetDay y m d)
      (fun y => by have := targetDay_step y d h1 h2; omega) hab
  have key : ∀ c, targetDay (c - 1) m d < n →
      ∀ y, n ≤ targetDay y m d → targetDay c m d ≤ targetDay y m d := by
    intro c hc y hy
    by_cases hyc : y ≤ c - 1
    · have := mono hyc
      omega
    · exact mono (by omega)
  have g1 : 146097 * (400 * n / 146097) ≤ 400 * n := by omega
  have g2 : 400 * n < 146097 * (400 * n / 146097) + 146097 := by omega
  simp only [firstTarget]
  generalize 400 * n / 146097 = g at *
  have lo : targetDay (g - 1) m d < n := by
    have a := targetDay_bounds (g - 1) m d hd
    have b := daysBeforeYear_scale (g - 1)
    omega
  have hi : n ≤ targetDay (g + 3) m d := by
    have a := targetDay_bounds (g + 3) m d hd
    have b := daysBeforeYear_scale (g + 3)
    omega
  have e1 : g + 1 - 1 = g := by omega
  have e2 : g + 2 - 1 = g + 1 := by omega
  have e3 : g + 3 - 1 = g + 2 := by omega
  have k1 := key (g + 1)
  have k2 := key (g + 2)
  have k3 := key (g + 3)
  rw [e1] at k1
  rw [e2] at k2
  rw [e3] at k3
  split
  · exact ⟨by omega, ⟨g, rfl⟩, key g lo⟩
  · split
    · exact ⟨by omega, ⟨g + 1, rfl⟩, k1 (by omega)⟩
    · split
      · exact ⟨by omega, ⟨g + 2, rfl⟩, k2 (by omega)⟩
      · exact ⟨hi, ⟨g + 3, rfl⟩, k3 (by omega)⟩

theorem anchoredEnds_length (w : Int) (d : AnchorDay) (rule : AnchorRule) (n : Int)
    (ms : List Int) : (anchoredEnds w d rule n ms).length = ms.length := by
  induction ms generalizing n with
  | nil => rfl
  | cons m ms ih => simp only [anchoredEnds, List.length_cons, ih]

end FiscalModel
