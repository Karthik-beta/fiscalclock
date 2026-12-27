-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Periods

/-! Pieces of a run of days, for lists of any length. -/

namespace FiscalModel

theorem incr_le_last {a : Int} {r : List Int} (h : Incr a r) : a ≤ lastCut a r := by
  induction r generalizing a with
  | nil => simp [lastCut]
  | cons b r ih =>
    simp only [Incr] at h
    have := ih h.2
    simp only [lastCut]
    omega

theorem incr_mem {a x : Int} {r : List Int} (h : Incr a r) (hx : x ∈ r) : a < x := by
  induction r generalizing a with
  | nil => simp at hx
  | cons b r ih =>
    simp only [Incr] at h
    rcases List.mem_cons.1 hx with e | hx
    · omega
    · have := ih h.2 hx
      omega

theorem lastCut_mem (a : Int) (r : List Int) : lastCut a r ∈ a :: r := by
  induction r generalizing a with
  | nil => simp [lastCut]
  | cons b r ih =>
    simp only [lastCut]
    exact List.mem_cons_of_mem _ (ih b)

/-- A further cut after the last one. -/
theorem incr_append {a b : Int} {r : List Int} (h : Incr a r) (hb : lastCut a r < b) :
    Incr a (r ++ [b]) ∧ lastCut a (r ++ [b]) = b := by
  induction r generalizing a with
  | nil =>
    simp only [lastCut] at hb
    simp [Incr, lastCut, hb]
  | cons x r ih =>
    simp only [Incr] at h
    simp only [lastCut] at hb
    have := ih h.2 hb
    simp only [List.cons_append, Incr, lastCut]
    exact ⟨⟨h.1, this.1⟩, this.2⟩

theorem piece_isSome {a : Int} {r : List Int} {k : Nat} :
    (∃ i, piece? a r k = some i) ↔ k < r.length := by
  induction r generalizing a k with
  | nil => simp [piece?]
  | cons b r ih =>
    cases k with
    | zero => simp [piece?]
    | succ k =>
      simp only [piece?, List.length_cons]
      rw [ih]
      omega

theorem piece_bounds {a : Int} {r : List Int} {k : Nat} {i : Interval} (h : Incr a r)
    (hp : piece? a r k = some i) :
    a ≤ i.start ∧ i.start < i.endExclusive ∧ i.endExclusive ≤ lastCut a r := by
  induction r generalizing a k with
  | nil => simp [piece?] at hp
  | cons b r ih =>
    simp only [Incr] at h
    have hl := incr_le_last h.2
    cases k with
    | zero =>
      simp only [piece?, Option.some.injEq] at hp
      subst hp
      simp only [lastCut]
      omega
    | succ k =>
      simp only [piece?] at hp
      have := ih h.2 hp
      simp only [lastCut]
      omega

theorem piece_unique {a n : Int} {r : List Int} {j k : Nat} {i i' : Interval} (h : Incr a r)
    (hj : piece? a r j = some i) (hk : piece? a r k = some i')
    (cj : i.Contains n) (ck : i'.Contains n) : j = k := by
  induction r generalizing a j k with
  | nil => simp [piece?] at hj
  | cons b r ih =>
    simp only [Incr] at h
    unfold Interval.Contains at cj ck
    rcases j with _ | j <;> rcases k with _ | k
    · rfl
    · simp only [piece?, Option.some.injEq] at hj hk
      subst hj
      have := piece_bounds h.2 hk
      simp only at cj
      omega
    · simp only [piece?, Option.some.injEq] at hj hk
      subst hk
      have := piece_bounds h.2 hj
      simp only at ck
      omega
    · simp only [piece?] at hj hk
      have := ih h.2 hj hk
      omega

theorem piece_adjacent {a : Int} {r : List Int} {k : Nat} {i j : Interval}
    (hi : piece? a r k = some i) (hj : piece? a r (k + 1) = some j) :
    i.endExclusive = j.start := by
  induction r generalizing a k with
  | nil => simp [piece?] at hi
  | cons b r ih =>
    simp only [piece?] at hj
    cases k with
    | zero =>
      simp only [piece?, Option.some.injEq] at hi
      subst hi
      cases r with
      | nil => simp [piece?] at hj
      | cons c r =>
        simp only [piece?, Option.some.injEq] at hj
        subst hj
        rfl
    | succ k =>
      simp only [piece?] at hi
      exact ih hi hj

theorem piece_first {a : Int} {r : List Int} (h : 0 < r.length) :
    ∃ i, piece? a r 0 = some i ∧ i.start = a := by
  cases r with
  | nil => simp at h
  | cons b r => exact ⟨⟨a, b⟩, rfl, rfl⟩

theorem piece_last {a : Int} {r : List Int} (h : 0 < r.length) :
    ∃ i, piece? a r (r.length - 1) = some i ∧ i.endExclusive = lastCut a r := by
  induction r generalizing a with
  | nil => simp at h
  | cons b r ih =>
    cases r with
    | nil => exact ⟨⟨a, b⟩, rfl, rfl⟩
    | cons c r =>
      obtain ⟨i, hi, he⟩ := ih (a := b) (by simp)
      exact ⟨i, hi, he⟩

theorem findPiece_sound {n a : Int} {r : List Int} {k : Nat} (h : findPiece n a r = some k) :
    ∃ i, piece? a r k = some i ∧ i.Contains n := by
  induction r generalizing a k with
  | nil => simp [findPiece] at h
  | cons b r ih =>
    simp only [findPiece] at h
    split at h
    · rename_i hc
      injection h with h
      subst h
      exact ⟨⟨a, b⟩, rfl, hc⟩
    · obtain ⟨j, hj, e⟩ := Option.map_eq_some_iff.1 h
      subst e
      exact ih hj

theorem findPiece_exists {n a : Int} {r : List Int} (h1 : a ≤ n) (h2 : n < lastCut a r) :
    ∃ k, findPiece n a r = some k := by
  induction r generalizing a with
  | nil =>
    simp only [lastCut] at h2
    omega
  | cons b r ih =>
    simp only [lastCut] at h2
    by_cases c : a ≤ n ∧ n < b
    · exact ⟨0, by simp only [findPiece, ite_eq_left c]⟩
    · obtain ⟨k, hk⟩ := ih (a := b) (by omega) h2
      exact ⟨k + 1, by simp only [findPiece, ite_eq_right c, hk, Option.map_some]⟩

theorem findPiece_eq {n a : Int} {r : List Int} {k : Nat} {i : Interval} (h : Incr a r)
    (hp : piece? a r k = some i) (hc : i.Contains n) : findPiece n a r = some k := by
  have hb := piece_bounds h hp
  have hc' := hc
  unfold Interval.Contains at hc'
  obtain ⟨j, hj⟩ := findPiece_exists (n := n) (a := a) (r := r) (by omega) (by omega)
  obtain ⟨i', hp', hc''⟩ := findPiece_sound hj
  rw [hj, piece_unique h hp' hp hc'' hc]

/-! ### Entries of a table from a listed day on -/

theorem filter_from {s a : Int} {r : List Int} (h : Incr a r) (hs : s ∈ a :: r) :
    ∃ r', (a :: r).filter (fun e => s ≤ e) = s :: r' ∧ Incr s r' ∧
      ∀ x, x ∈ a :: r → s < x → x ∈ r' := by
  induction r generalizing a with
  | nil =>
    have e : s = a := by simpa using hs
    subst e
    refine ⟨[], by simp, by simp [Incr], ?_⟩
    intro x hx hl
    have : x = s := by simpa using hx
    omega
  | cons b r ih =>
    by_cases e : s = a
    · subst e
      refine ⟨b :: r, ?_, h, ?_⟩
      · refine List.filter_eq_self.2 ?_
        intro x hx
        rcases List.mem_cons.1 hx with e | hx
        · simp [e]
        · have := incr_mem h hx
          simp
          omega
      · intro x hx hl
        rcases List.mem_cons.1 hx with e | hx
        · omega
        · exact hx
    · have hm : s ∈ b :: r := by
        rcases List.mem_cons.1 hs with e' | hm
        · exact absurd e' e
        · exact hm
      have hl := incr_mem h hm
      simp only [Incr] at h
      obtain ⟨r', h1, h2, h3⟩ := ih h.2 hm
      refine ⟨r', ?_, h2, ?_⟩
      · rw [List.filter_cons_of_neg (by simp; omega)]
        exact h1
      · intro x hx hlt
        rcases List.mem_cons.1 hx with e' | hx
        · omega
        · exact h3 x hx hlt

theorem take_to {s t : Int} {r : List Int} (h : Incr s r) (ht : t ∈ r) :
    Incr s (r.take ((r.filter fun e => e < t).length + 1)) ∧
      lastCut s (r.take ((r.filter fun e => e < t).length + 1)) = t ∧
      (r.take ((r.filter fun e => e < t).length + 1)).length =
        (r.filter fun e => e < t).length + 1 := by
  induction r generalizing s with
  | nil => simp at ht
  | cons b r ih =>
    simp only [Incr] at h
    by_cases e : t = b
    · have hf : (b :: r).filter (fun e => e < t) = [] := by
        refine List.filter_eq_nil_iff.2 ?_
        intro x hx
        rcases List.mem_cons.1 hx with e' | hx
        · simp
          omega
        · have := incr_mem h.2 hx
          simp
          omega
      rw [hf]
      simp [Incr, lastCut, h.1, e]
    · have hm : t ∈ r := by
        rcases List.mem_cons.1 ht with e' | hm
        · exact absurd e' e
        · exact hm
      have hl := incr_mem h.2 hm
      obtain ⟨i1, i2, i3⟩ := ih h.2 hm
      rw [List.filter_cons_of_pos (by simp; omega), List.length_cons, List.take_succ_cons]
      simp only [Incr, lastCut, List.length_cons]
      exact ⟨⟨h.1, i1⟩, i2, by omega⟩

end FiscalModel
