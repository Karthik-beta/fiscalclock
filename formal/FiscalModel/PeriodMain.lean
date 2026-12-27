-- SPDX-FileCopyrightText: The fiscalclock contributors
-- SPDX-License-Identifier: MIT OR Apache-2.0

import FiscalModel.Pieces
import FiscalModel.Targets

/-! The main theorems of stage 2. -/

namespace FiscalModel

/-! ## Fiscal years, by rule or by table -/

theorem tableYear_piece {a y : Int} {r : List Int} (h : y.toNat < r.length) :
    piece? a r y.toNat = some (tableYear (a :: r) y) := by
  obtain ⟨i, hi⟩ := piece_isSome (a := a).2 h
  simp only [tableYear, hi, Option.getD_some]

theorem entries_cons {b : List Int} (h : EntriesOk b) :
    ∃ a r, b = a :: r ∧ Incr a r := by
  cases b with
  | nil => exact absurd h.2.2 (by simp)
  | cons a r => exact ⟨a, r, rfl, h.2.2⟩

theorem calendar_year_nonempty (c : Calendar) (h : c.BlockValid) {y : Int}
    (hy : c.Produces y) : (c.yearBounds y).start < (c.yearBounds y).endExclusive := by
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    rw [e] at h1
    simp only [Calendar.yearBounds, e]
    exact year_nonempty ⟨block, c.startsOn⟩ h1 y
  | table b =>
    rw [e] at h1
    obtain ⟨a, r, rfl, hi⟩ := entries_cons h1
    simp only [Calendar.Produces, e, List.length_cons] at hy
    simp only [Calendar.yearBounds, e]
    exact (piece_bounds hi (tableYear_piece (by omega))).2.1

theorem calendar_year_unique (c : Calendar) (h : c.BlockValid) {n y z : Int}
    (py : c.Produces y) (pz : c.Produces z) (hy : (c.yearBounds y).Contains n)
    (hz : (c.yearBounds z).Contains n) : y = z := by
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    rw [e] at h1
    simp only [Calendar.yearBounds, e] at hy hz
    exact year_unique ⟨block, c.startsOn⟩ h1 hy hz
  | table b =>
    rw [e] at h1
    obtain ⟨a, r, rfl, hi⟩ := entries_cons h1
    simp only [Calendar.Produces, e, List.length_cons] at py pz
    simp only [Calendar.yearBounds, e] at hy hz
    have := piece_unique hi (tableYear_piece (by omega)) (tableYear_piece (by omega)) hy hz
    omega

/-- The year after `y` exists and starts where `y` ends, unless `y` ends at or after every
year boundary that the `year` block has. -/
theorem calendar_next_year (c : Calendar) (h : c.BlockValid) {y l : Int} (hy : c.Produces y)
    (hl : ∃ z, c.Produces z ∧ ((c.yearBounds z).start = l ∨ (c.yearBounds z).endExclusive = l))
    (hlt : (c.yearBounds y).endExclusive < l) :
    c.Produces (y + 1) ∧ (c.yearBounds (y + 1)).start = (c.yearBounds y).endExclusive := by
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    simp only [Calendar.Produces, Calendar.yearBounds, e]
    exact ⟨trivial, (year_adjacent ⟨block, c.startsOn⟩ y).symm⟩
  | table b =>
    rw [e] at h1
    obtain ⟨a, r, rfl, hi⟩ := entries_cons h1
    obtain ⟨z, pz, hz⟩ := hl
    simp only [Calendar.Produces, e, List.length_cons] at hy pz
    simp only [Calendar.yearBounds, e] at hz hlt
    have bz := piece_bounds hi (tableYear_piece (y := z) (by omega))
    have py := tableYear_piece (a := a) (y := y) (r := r) (by omega)
    have en : (y + 1).toNat = y.toNat + 1 := by omega
    have hn : (y + 1).toNat < r.length := by
      by_cases hn : (y + 1).toNat < r.length
      · exact hn
      · obtain ⟨i, hp, he⟩ := piece_last (a := a) (r := r) (by omega)
        have ek : r.length - 1 = y.toNat := by omega
        rw [ek, py] at hp
        injection hp with hp
        rw [hp] at hlt
        omega
    have pn := tableYear_piece (a := a) hn
    simp only [Calendar.Produces, Calendar.yearBounds, e, List.length_cons]
    refine ⟨by omega, ?_⟩
    rw [en] at pn
    exact (piece_adjacent py pn).symm

/-! ## Regular periods of each subdivision -/

/-- The cuts of year `y` go from its first day to its end, and give the right number of
periods. -/
def Calendar.Tiled (c : Calendar) (y : Int) : Prop :=
  Incr (c.yearBounds y).start (c.periodEnds y) ∧
    lastCut (c.yearBounds y).start (c.periodEnds y) = (c.yearBounds y).endExclusive ∧
    (c.periodEnds y).length = c.periodCount

theorem calendarMonths_tiled (c : Calendar) (h : c.BlockValid) {day : Int} {q : List Nat}
    (hs : c.subdivision = .calendarMonths day q) (y : Int) : c.Tiled y := by
  have h1 := h.1
  have h2 := h.2.1
  rw [hs] at h2
  cases e : c.year with
  | table b => simp [e, Subdivision.Ok] at h2
  | rule block =>
    cases block with
    | weekBased edge m d rule => simp [e, Subdivision.Ok] at h2
    | fixedDate m d short =>
      simp only [e, Subdivision.Ok] at h2
      simp only [e, YearRule.Ok, YearBlock.Valid] at h1
      obtain ⟨d1, _, ed, _⟩ := h2
      subst ed
      have start : ∀ z : Int, monthStart day short (12 * z + (m - 1)) = fixedStart z m day short := by
        intro z
        have e1 : (12 * z + (m - 1)) / 12 = z := by omega
        have e2 : (12 * z + (m - 1)) % 12 + 1 = m := by omega
        simp only [monthStart, e1, e2]
      obtain ⟨i1, i2, i3⟩ := monthsAfter_spec short d1 (12 * y + (m - 1)) 11
      have last := monthStart_lt short d1 (12 * y + (m - 1) + 11)
      have e12 : 12 * y + (m - 1) + 11 + 1 = 12 * (y + 1) + (m - 1) := by omega
      rw [e12, start] at last
      rw [start] at i1 i2
      have i2' : lastCut (fixedStart y m day short)
          (monthsAfter day short (12 * y + (m - 1)) 11) < fixedStart (y + 1) m day short := by
        rw [i2]
        exact last
      have := incr_append i1 i2'
      simp only [Calendar.Tiled, Calendar.periodEnds, Calendar.periodCount, Calendar.yearBounds,
        Definition.yearBounds, hs, e, List.length_append, i3]
      exact ⟨this.1, this.2, rfl⟩

theorem weekPattern_tiled (c : Calendar) (h : c.BlockValid) {p q : List Nat} {x : Option Nat}
    (hs : c.subdivision = .weekPattern p q x none) (y : Int) : c.Tiled y := by
  have h1 := h.1
  have h2 := h.2.1
  rw [hs] at h2
  cases e : c.year with
  | table b => simp [e, Subdivision.Ok] at h2
  | rule block =>
    cases block with
    | fixedDate m d short => cases x <;> simp [e, Subdivision.Ok] at h2
    | weekBased edge m d rule =>
      cases x with
      | none => simp [e, Subdivision.Ok] at h2
      | some k =>
        simp only [e, Subdivision.Ok, PatternOk] at h2
        obtain ⟨⟨_, pos, sum⟩, _, k1, k2⟩ := h2
        rw [e] at h1
        have len := weekBased_year_length ⟨.weekBased edge m d rule, c.startsOn⟩ h1 rfl y
        have ey : c.yearBounds y =
            (Definition.mk (.weekBased edge m d rule) c.startsOn).yearBounds y := by
          simp only [Calendar.yearBounds, e]
        rw [← ey] at len
        simp only [Calendar.Tiled, Calendar.periodEnds, Calendar.periodCount, hs]
        split
        · rename_i long
          obtain ⟨a1, a2, a3⟩ := addWeek_spec p (k - 1) (by omega) pos
          obtain ⟨i1, i2, i3⟩ := weeksFrom_spec (c.yearBounds y).start _ a3
          refine ⟨i1, ?_, by omega⟩
          unfold Interval.length at long
          omega
        · rename_i short
          obtain ⟨i1, i2, i3⟩ := weeksFrom_spec (c.yearBounds y).start _ pos
          refine ⟨i1, ?_, by omega⟩
          unfold Interval.length at len short
          omega

theorem stub_tiled (c : Calendar) (h : c.BlockValid) {p q : List Nat} {x : Option Nat}
    {s : StubAnchor} (hs : c.subdivision = .weekPattern p q x (some s)) {y : Int}
    (hy : c.StubOk p s y) : c.Tiled y := by
  have h2 := h.2.1
  rw [hs] at h2
  have pat : PatternOk p := by
    cases e : c.year with
    | table b => simp [e, Subdivision.Ok] at h2
    | rule block =>
      cases block <;> cases x <;> simp only [e, Subdivision.Ok] at h2
      exact h2.1
  obtain ⟨len, pos, _⟩ := pat
  have mid : ∀ w ∈ middle p, 1 ≤ w := fun w hw =>
    pos w (List.mem_of_mem_tail (List.dropLast_subset _ hw))
  have ml : (middle p).length = p.length - 1 - 1 := by
    simp only [middle, List.length_dropLast, List.length_tail]
  obtain ⟨i1, i2, i3⟩ := weeksFrom_spec (c.stubGrid s y) _ mid
  simp only [Calendar.StubOk] at hy
  have grid : Incr (c.yearBounds y).start
      (c.stubGrid s y :: weeksFrom (c.stubGrid s y) (middle p)) := by
    simp only [Incr]
    exact ⟨by omega, i1⟩
  have := incr_append (b := (c.yearBounds y).endExclusive) grid (by
    simp only [lastCut]
    omega)
  simp only [Calendar.Tiled, Calendar.periodEnds, Calendar.periodCount, hs]
  refine ⟨this.1, this.2, ?_⟩
  simp only [List.length_append, List.length_cons, List.length_nil]
  omega

theorem anchored_tiled (c : Calendar) {ms : List Int} {d : AnchorDay} {rule : AnchorRule}
    {q : List Nat} (hs : c.subdivision = .anchored ms d rule q) {y : Int}
    (hy : c.AnchoredOk y) : c.Tiled y := by
  refine ⟨hy.2, hy.1, ?_⟩
  simp only [Calendar.periodEnds, Calendar.periodCount, hs]
  exact anchoredEnds_length ..

theorem table_tiled (c : Calendar) (h : c.BlockValid) {b : List Int} {q : List Nat}
    (hs : c.subdivision = .table b q) (ht : c.TableOk b q) {y : Int} (hy : c.IsYear y) :
    c.Tiled y := by
  have h2 := h.2.1
  rw [hs] at h2
  obtain ⟨a, r, rfl, hi⟩ := entries_cons h2.1
  obtain ⟨_, t2, t3, t4⟩ := ht
  simp only [Calendar.IsYear, hs] at hy
  obtain ⟨py, y1, y2⟩ := hy
  have ne := calendar_year_nonempty c h py
  have count := t4 y ⟨py, y1, y2⟩
  have first : (c.yearBounds y).start ∈ a :: r := by
    by_cases e : (c.yearBounds y).start = a
    · rw [e]
      exact List.mem_cons_self
    · simp only [tableSpan] at y1
      exact t3 y ⟨py, by simp only [tableSpan]; omega, by omega⟩
  have last : (c.yearBounds y).endExclusive ∈ a :: r := by
    by_cases e : (c.yearBounds y).endExclusive = (tableSpan (a :: r)).endExclusive
    · rw [e]
      exact lastCut_mem a r
    · obtain ⟨pn, en⟩ := calendar_next_year c h py t2 (by omega)
      have := t3 (y + 1) ⟨pn, by omega, by omega⟩
      rwa [en] at this
  obtain ⟨r', f1, f2, f3⟩ := filter_from hi first
  have tk := take_to f2 (f3 _ last ne)
  simp only [listedIn, f1] at count
  rw [List.filter_cons_of_pos (by simp; exact ne), List.length_cons] at count
  rw [count] at tk
  simp only [Calendar.Tiled, Calendar.periodEnds, Calendar.periodCount, hs, f1, List.tail_cons]
  exact tk

theorem supported_tiled (c : Calendar) (h : c.Valid) {y : Int} (hy : c.Supported y) :
    c.Tiled y := by
  obtain ⟨hb, hx⟩ := h
  unfold Calendar.CrossValid at hx
  cases hs : c.subdivision with
  | calendarMonths day q => exact calendarMonths_tiled c hb hs y
  | weekPattern p q x stub =>
    cases stub with
    | none => exact weekPattern_tiled c hb hs y
    | some s =>
      simp only [hs] at hx
      exact stub_tiled c hb hs (hx y ⟨hy.1.1, hy.2⟩)
  | anchored ms d rule q =>
    simp only [hs] at hx
    exact anchored_tiled c hs (hx y ⟨hy.1.1, hy.2⟩)
  | table b q =>
    simp only [hs] at hx
    exact table_tiled c hb hs hx hy.1

/-! ## The regular periods tile the year -/

theorem periodBounds_succ (c : Calendar) (y : Int) (k : Nat) :
    c.periodBounds y (k + 1) = piece? (c.yearBounds y).start (c.periodEnds y) k := by
  simp [Calendar.periodBounds]

/-- In a supported fiscal year of a valid definition, the regular periods are numbered from
1 to `periodCount`, none is empty, the first starts with the year, each later one starts
where the one before ends, and the last ends with the year. -/
theorem regular_periods_tile (c : Calendar) (h : c.Valid) {y : Int} (hy : c.Supported y) :
    (∀ k, (∃ i, c.periodBounds y k = some i) ↔ 1 ≤ k ∧ k ≤ c.periodCount) ∧
    (∀ k i, c.periodBounds y k = some i → i.start < i.endExclusive) ∧
    (∃ i, c.periodBounds y 1 = some i ∧ i.start = (c.yearBounds y).start) ∧
    (∀ k i j, c.periodBounds y k = some i → c.periodBounds y (k + 1) = some j →
      i.endExclusive = j.start) ∧
    (∃ i, c.periodBounds y c.periodCount = some i ∧
      i.endExclusive = (c.yearBounds y).endExclusive) := by
  obtain ⟨t1, t2, t3⟩ := supported_tiled c h hy
  have ne := calendar_year_nonempty c h.1 hy.1.1
  have pos : 0 < (c.periodEnds y).length := by
    cases e : c.periodEnds y with
    | nil =>
      rw [e] at t2
      simp only [lastCut] at t2
      omega
    | cons => simp
  refine ⟨?_, ?_, ?_, ?_, ?_⟩
  · intro k
    cases k with
    | zero => simp [Calendar.periodBounds]
    | succ k =>
      rw [periodBounds_succ, piece_isSome]
      omega
  · intro k i hi
    cases k with
    | zero => simp [Calendar.periodBounds] at hi
    | succ k =>
      rw [periodBounds_succ] at hi
      exact (piece_bounds t1 hi).2.1
  · rw [periodBounds_succ]
    exact piece_first pos
  · intro k i j hi hj
    cases k with
    | zero => simp [Calendar.periodBounds] at hi
    | succ k =>
      rw [periodBounds_succ] at hi hj
      exact piece_adjacent hi hj
  · obtain ⟨i, hi, he⟩ := piece_last (a := (c.yearBounds y).start) pos
    refine ⟨i, ?_, by omega⟩
    have e : c.periodCount = (c.periodEnds y).length - 1 + 1 := by omega
    rw [e, periodBounds_succ]
    exact hi

/-- A special period holds no day. -/
theorem special_period_empty (c : Calendar) (y : Int) (k : Nat) (i : Interval)
    (h : c.specialBounds y k = some i) (n : Int) : ¬ i.Contains n := by
  unfold Calendar.specialBounds at h
  split at h
  · injection h with h
    subst h
    unfold Interval.Contains
    simp only
    omega
  · contradiction

/-! ## Every supported day is in one fiscal year, one regular period and one week -/

theorem inPeriod_unique (c : Calendar) (h : c.Valid) {y : Int} (hy : c.Supported y)
    {j k : Nat} {n : Int} (hj : c.InPeriod y j n) (hk : c.InPeriod y k n) : j = k := by
  obtain ⟨i, hi, ci⟩ := hj
  obtain ⟨i', hi', ci'⟩ := hk
  cases j with
  | zero => simp [Calendar.periodBounds] at hi
  | succ j =>
    cases k with
    | zero => simp [Calendar.periodBounds] at hi'
    | succ k =>
      rw [periodBounds_succ] at hi hi'
      rw [piece_unique (supported_tiled c h hy).1 hi hi' ci ci']

theorem inWeek_unique (c : Calendar) {y j k n : Int} (hj : c.InWeek y j n)
    (hk : c.InWeek y k n) : j = k :=
  week_unique _ _ hj.1 hk.1 hj.2.2 hk.2.2

/-- For a valid definition without `exceptions`, every day in a supported fiscal year is in
exactly one fiscal year of the calendar, in exactly one regular period of that year and in
exactly one week of that year. -/
theorem exactly_one_year_period_and_week (c : Calendar) (h : c.Valid) (n : Int)
    (hn : c.SupportedDay n) :
    ∃ y, c.Supported y ∧ (c.yearBounds y).Contains n ∧
      (∀ y', c.IsYear y' → (c.yearBounds y').Contains n → y' = y) ∧
      (∃ k, c.InPeriod y k n ∧ ∀ k', c.InPeriod y k' n → k' = k) ∧
      (∃ k, c.InWeek y k n ∧ ∀ k', c.InWeek y k' n → k' = k) := by
  obtain ⟨y, hy, hc⟩ := hn
  obtain ⟨_, t2, _⟩ := supported_tiled c h hy
  have hc' := hc
  unfold Interval.Contains at hc'
  obtain ⟨k, hk⟩ := findPiece_exists (n := n) (r := c.periodEnds y) hc'.1 (by omega)
  obtain ⟨i, hi, ci⟩ := findPiece_sound hk
  have hp : c.InPeriod y (k + 1) n := ⟨i, by rw [periodBounds_succ]; exact hi, ci⟩
  have hw : c.InWeek y _ n := weekOf_spec c.startsOn.index _ hc
  exact ⟨y, hy, hc, fun y' h' hc' => calendar_year_unique c h.1 h'.1 hy.1.1 hc' hc,
    ⟨_, hp, fun k' h' => inPeriod_unique c h hy h' hp⟩,
    ⟨_, hw, fun k' h' => inWeek_unique c h' hw⟩⟩

theorem locateYear_sound (c : Calendar) (h : c.BlockValid) {n y : Int}
    (hl : c.locateYear n = some y) : (c.yearBounds y).Contains n := by
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    rw [e] at h1
    simp only [Calendar.locateYear, e, Option.some.injEq] at hl
    subst hl
    simp only [Calendar.yearBounds, e]
    exact locateYear_contains ⟨block, c.startsOn⟩ h1 n
  | table b =>
    rw [e] at h1
    obtain ⟨a, r, rfl, _⟩ := entries_cons h1
    simp only [Calendar.locateYear, e] at hl
    obtain ⟨k, hk, ek⟩ := Option.map_eq_some_iff.1 hl
    subst ek
    obtain ⟨i, hi, ci⟩ := findPiece_sound hk
    simp only [Calendar.yearBounds, e, tableYear, Int.ofNat_eq_natCast, Int.toNat_natCast, hi, Option.getD_some]
    exact ci

theorem locateYear_complete (c : Calendar) (h : c.BlockValid) {n y : Int} (py : c.Produces y)
    (hc : (c.yearBounds y).Contains n) : c.locateYear n = some y := by
  have h1 := h.1
  cases e : c.year with
  | rule block =>
    rw [e] at h1
    simp only [Calendar.yearBounds, e] at hc
    simp only [Calendar.locateYear, e]
    rw [year_unique ⟨block, c.startsOn⟩ h1 (locateYear_contains ⟨block, c.startsOn⟩ h1 n) hc]
  | table b =>
    rw [e] at h1
    obtain ⟨a, r, rfl, hi⟩ := entries_cons h1
    simp only [Calendar.Produces, e, List.length_cons] at py
    simp only [Calendar.yearBounds, e] at hc
    simp only [Calendar.locateYear, e,
      findPiece_eq hi (tableYear_piece (y := y) (by omega)) hc, Option.map_some,
      Option.some.injEq, Int.ofNat_eq_natCast]
    omega

/-- `locate` returns year `y`, period `k` and week `w` exactly when `y` is a supported fiscal
year that holds the day, `k` is a regular period of `y` that holds it, and `w` is a week of
`y` that holds it. -/
theorem calendar_locate_eq_some_iff (c : Calendar) (h : c.Valid) (n y : Int) (k : Nat)
    (w : Int) :
    c.locate n = some (y, k, w) ↔
      c.Supported y ∧ (c.yearBounds y).Contains n ∧ c.InPeriod y k n ∧ c.InWeek y w n := by
  unfold Calendar.locate
  constructor
  · intro e
    split at e
    · contradiction
    · rename_i z hz
      split at e
      · rename_i hs
        obtain ⟨j, hj, ej⟩ := Option.map_eq_some_iff.1 e
        injection ej with e1 ej
        injection ej with e2 e3
        subst e1
        subst e2
        subst e3
        have hc := locateYear_sound c h.1 hz
        obtain ⟨i, hi, ci⟩ := findPiece_sound hj
        exact ⟨hs, hc, ⟨i, by rw [periodBounds_succ]; exact hi, ci⟩,
          weekOf_spec c.startsOn.index _ hc⟩
      · contradiction
  · intro ⟨hs, hc, hp, hw⟩
    have ew := inWeek_unique c hw (weekOf_spec c.startsOn.index _ hc)
    obtain ⟨i, hi, ci⟩ := hp
    cases k with
    | zero => simp [Calendar.periodBounds] at hi
    | succ k =>
      rw [periodBounds_succ] at hi
      rw [locateYear_complete c h.1 hs.1.1 hc]
      simp only [ite_eq_left hs, findPiece_eq (supported_tiled c h hs).1 hi ci, Option.map_some,
        ← ew]

/-- `locate` returns nothing exactly for the days in no supported fiscal year. -/
theorem calendar_locate_eq_none_iff (c : Calendar) (h : c.Valid) (n : Int) :
    c.locate n = none ↔ ¬ c.SupportedDay n := by
  constructor
  · intro e hn
    obtain ⟨y, hy, hc, _, ⟨k, hk, _⟩, ⟨w, hw, _⟩⟩ := exactly_one_year_period_and_week c h n hn
    rw [(calendar_locate_eq_some_iff c h n y k w).2 ⟨hy, hc, hk, hw⟩] at e
    contradiction
  · intro hn
    cases e : c.locate n with
    | none => rfl
    | some x =>
      obtain ⟨y, k, w⟩ := x
      have := (calendar_locate_eq_some_iff c h n y k w).1 e
      exact absurd ⟨y, this.1, this.2.1⟩ hn

end FiscalModel
