-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.PeriodMain

/-! `Calendar.Valid` can be decided by running it: its checks over all years need only the
years that can touch the supported range. -/

namespace FiscalModel

/-- Every year of the `year` block with a boundary between 0001-01-02 and 9999-12-31. -/
def Calendar.candidates (c : Calendar) : List Int :=
  match c.year with
  | .rule _ => (List.range 10003).map fun i : Nat => (i : Int) - 1
  | .table b => (List.range b.length).map Int.ofNat

theorem mem_candidates (c : Calendar) (h : c.BlockValid) {y : Int} (py : c.Produces y)
    (hy : (dayNumber 1 1 2 ≤ (c.yearBounds y).start ∧
        (c.yearBounds y).start ≤ dayNumber 9999 12 31) ∨
      (dayNumber 1 1 2 ≤ (c.yearBounds y).endExclusive ∧
        (c.yearBounds y).endExclusive ≤ dayNumber 9999 12 31)) : y ∈ c.candidates := by
  have k1 : dayNumber 1 1 2 = 2 := by decide +kernel
  have k2 : dayNumber 9999 12 31 = 3652059 := by decide +kernel
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    rw [e] at h1
    simp only [Calendar.yearBounds, e, k1, k2] at hy
    have a := year_start_scale ⟨block, c.startsOn⟩ h1 y
    have b := year_start_scale ⟨block, c.startsOn⟩ h1 (y + 1)
    rw [← year_adjacent] at b
    simp only [Calendar.candidates, e]
    exact List.mem_map.2 ⟨(y + 1).toNat, List.mem_range.2 (by omega), by omega⟩
  | table b =>
    simp only [Calendar.Produces, e] at py
    simp only [Calendar.candidates, e]
    exact List.mem_map.2 ⟨y.toNat, List.mem_range.2 (by omega), Int.toNat_of_nonneg py.1⟩

def decideAll (l : List Int) (G Q : Int → Prop) [DecidablePred G] [DecidablePred Q]
    (hG : ∀ y, G y → y ∈ l) : Decidable (∀ y, G y → Q y) :=
  decidable_of_iff (∀ y, y ∈ l → G y → Q y)
    ⟨fun h y hg => h y (hG y hg) hg, fun h y _ => h y⟩

def decideSome (l : List Int) (G : Int → Prop) [DecidablePred G]
    (hG : ∀ y, G y → y ∈ l) : Decidable (∃ y, G y) :=
  decidable_of_iff (∃ y, y ∈ l ∧ G y)
    ⟨fun ⟨y, _, hg⟩ => ⟨y, hg⟩, fun ⟨y, hg⟩ => ⟨y, hG y hg, hg⟩⟩

instance (c : Calendar) (p : List Nat) (s : StubAnchor) (y : Int) :
    Decidable (c.StubOk p s y) := inferInstanceAs (Decidable (_ ∧ _ ∧ _ ∧ _))

instance (c : Calendar) (y : Int) : Decidable (c.AnchoredOk y) :=
  inferInstanceAs (Decidable (_ ∧ _))

theorem inSpan_candidates (c : Calendar) (h : c.BlockValid) (y : Int)
    (hy : c.Produces y ∧ InSpan (c.yearBounds y)) : y ∈ c.candidates := by
  have k1 : dayNumber 9999 12 30 = 3652058 := by decide +kernel
  have k2 : dayNumber 9999 12 31 = 3652059 := by decide +kernel
  have ne := calendar_year_nonempty c h hy.1
  have s := hy.2
  unfold InSpan at s
  exact mem_candidates c h hy.1 (.inl (by omega))

def decideTable (c : Calendar) (h : c.BlockValid) (b : List Int) (q : List Nat)
    (hb : EntriesOk b) : Decidable (c.TableOk b q) :=
  have span : (dayNumber 1 1 2 ≤ (tableSpan b).start ∧
        (tableSpan b).start ≤ dayNumber 9999 12 31) ∧
      (dayNumber 1 1 2 ≤ (tableSpan b).endExclusive ∧
        (tableSpan b).endExclusive ≤ dayNumber 9999 12 31) := by
    obtain ⟨a, r, rfl, _⟩ := entries_cons hb
    exact ⟨hb.2.1 _ List.mem_cons_self, hb.2.1 _ (lastCut_mem a r)⟩
  have d1 := decideSome c.candidates
    (fun y => c.Produces y ∧ (c.yearBounds y).start = (tableSpan b).start)
    (fun _ hy => mem_candidates c h hy.1 (.inl (by have := hy.2; omega)))
  have d2 := decideSome c.candidates
    (fun y => c.Produces y ∧ ((c.yearBounds y).start = (tableSpan b).endExclusive ∨
      (c.yearBounds y).endExclusive = (tableSpan b).endExclusive))
    (fun _ hy => mem_candidates c h hy.1 (by have := hy.2; omega))
  have d3 := decideAll c.candidates
    (fun y => c.Produces y ∧ (tableSpan b).start < (c.yearBounds y).start ∧
      (c.yearBounds y).start < (tableSpan b).endExclusive)
    (fun y => (c.yearBounds y).start ∈ b)
    (fun _ hy => mem_candidates c h hy.1 (.inl (by have := hy.2; omega)))
  have d4 := decideAll c.candidates
    (fun y => c.Produces y ∧ (tableSpan b).start ≤ (c.yearBounds y).start ∧
      (c.yearBounds y).endExclusive ≤ (tableSpan b).endExclusive)
    (fun y => listedIn b (c.yearBounds y) = q.sum)
    (fun _ hy => mem_candidates c h hy.1 (.inl (by
      have := calendar_year_nonempty c h hy.1
      have := hy.2
      omega)))
  inferInstanceAs (Decidable (_ ∧ _ ∧ _ ∧ _))

def decideCross : (c : Calendar) → c.BlockValid → Decidable c.CrossValid
  | ⟨_, _, .calendarMonths _ _, _⟩, _ => .isTrue trivial
  | ⟨_, _, .weekPattern _ _ _ none, _⟩, _ => .isTrue trivial
  | ⟨year, s, .weekPattern p q x (some a), j⟩, h =>
      decideAll _ _ (Calendar.StubOk ⟨year, s, .weekPattern p q x (some a), j⟩ p a)
        (inSpan_candidates _ h)
  | ⟨year, s, .anchored ms d rule q, j⟩, h =>
      decideAll _ _ (Calendar.AnchoredOk ⟨year, s, .anchored ms d rule q, j⟩)
        (inSpan_candidates _ h)
  | ⟨_, _, .table b q, _⟩, h => decideTable _ h b q h.2.1.1

instance (c : Calendar) : Decidable c.Valid :=
  if h : c.BlockValid then
    have := decideCross c h
    decidable_of_iff c.CrossValid ⟨fun hx => ⟨h, hx⟩, fun hv => hv.2⟩
  else .isFalse fun hv => h hv.1

end FiscalModel
