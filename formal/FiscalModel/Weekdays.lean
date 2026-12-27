-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Model

/-! `anchor.rule` picks the day the spec describes. -/

namespace FiscalModel

theorem Weekday.index_bounds (w : Weekday) : 0 ≤ w.index ∧ w.index < 7 := by
  cases w <;> decide

theorem dayBefore_bounds (w : Int) : 0 ≤ dayBefore w ∧ dayBefore w < 7 := by
  unfold dayBefore
  omega

theorem boundary_weekday {w : Int} (t : Int) (rule : AnchorRule) (h1 : 0 ≤ w) (h2 : w < 7) :
    weekday (boundary w t rule) = w := by
  cases rule <;> simp only [boundary, weekday] <;> (repeat' split) <;> omega

/-- How many days before the target the picked day can be. It is never more than
`6 - slack` days after it. -/
def slack : AnchorRule → Int
  | .last => 6
  | .first => 0
  | .nearest => 3

theorem slack_bounds (rule : AnchorRule) : 0 ≤ slack rule ∧ slack rule ≤ 6 := by
  cases rule <;> decide

theorem boundary_near (w t : Int) (rule : AnchorRule) :
    t - slack rule ≤ boundary w t rule ∧ boundary w t rule ≤ t - slack rule + 6 := by
  cases rule <;> simp only [boundary, weekday, slack] <;> (repeat' split) <;> omega

/-- `boundary` is the day of the right weekday that the spec describes: for `last` the
latest on or before the target, for `first` the earliest on or after it, for `nearest`
the closest, at most three days away and never a tie. -/
theorem boundary_spec {w : Int} (t : Int) (rule : AnchorRule) (h1 : 0 ≤ w) (h2 : w < 7) :
    weekday (boundary w t rule) = w ∧
      match rule with
      | .last => boundary w t rule ≤ t ∧
          ∀ x, x ≤ t → weekday x = w → x ≤ boundary w t rule
      | .first => t ≤ boundary w t rule ∧
          ∀ x, t ≤ x → weekday x = w → boundary w t rule ≤ x
      | .nearest => (boundary w t rule - t).natAbs ≤ 3 ∧
          ∀ x, weekday x = w → x ≠ boundary w t rule →
            (boundary w t rule - t).natAbs < (x - t).natAbs := by
  have hw := boundary_weekday t rule h1 h2
  have hb := boundary_near w t rule
  refine ⟨hw, ?_⟩
  cases rule <;> simp only [slack, weekday] at hw hb ⊢ <;>
    refine ⟨by omega, ?_⟩ <;> intros <;> omega

/-- Two targets one calendar year apart give boundaries 52 or 53 weeks apart. -/
theorem boundary_step {w t t' : Int} (rule : AnchorRule) (h1 : 0 ≤ w) (h2 : w < 7)
    (h : t' - t = 365 ∨ t' - t = 366) :
    boundary w t' rule - boundary w t rule = 364 ∨
      boundary w t' rule - boundary w t rule = 371 := by
  have a := boundary_weekday t rule h1 h2
  have b := boundary_weekday t' rule h1 h2
  have c := boundary_near w t rule
  have d := boundary_near w t' rule
  unfold weekday at a b
  omega

end FiscalModel
