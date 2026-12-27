// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the sequence of fiscal years across `exceptions.history` (K7
//! of ADR-0054), for up to two entries, each with or without a transition. Run
//! by `.github/workflows/kani.yml`.
//!
//! The history proofs run the real `Timeline::new`, `year_in` and `year_at` on
//! rules with listed years, two in each table. `Timeline::new` asks a rule only
//! for `bounds`, `key_of` and, for the calendar's first and last years,
//! `key_range`. For `fixed_date` and `week_based` rules, the proofs in
//! `proofs.rs` show that `bounds` tile time and that `key_of` finds the year
//! that contains a date, and the last two proofs here cover the first and last
//! supported years. That the histories of such rules therefore tile time too is
//! argued, not proved.

use alloc::vec;

use super::period_proofs::*;
use super::proofs::*;
use super::*;
use crate::definition::{Change, FixedDate, Transition, WeekBased};

/// Any rule with two listed years of one period each.
fn any_table() -> Structure {
    let dates: [Date; 3] = core::array::from_fn(|_| any_day());
    kani::assume(Date::civil(1, 1, 2) <= dates[0] && dates[2] <= Date::MAX);
    kani::assume(dates[0] < dates[1] && dates[1] < dates[2]);
    Structure::Tabled(Tabled {
        year: YearRule::Table(Vec::from(dates)),
        boundaries: Vec::from(dates),
        quarters: vec![1],
    })
}

/// Any entry that `cross_block_errors` accepts after a regime of `previous`
/// that began on `previous_from`: the change falls after that day and on a
/// boundary of `previous`, and `from` on the first day of a year of its own.
fn any_change(
    previous: &Structure,
    previous_from: Option<Date>,
    week_start: Weekday,
    with_transition: bool,
) -> Change {
    let (from, start) = (any_day(), any_day());
    let transition = with_transition.then(|| Transition {
        start,
        subdivision: TransitionSubdivision::WeekPattern {
            periods: vec![1],
            quarters: vec![1],
        },
    });
    kani::assume(!with_transition || start < from);
    let change = Change {
        from,
        transition,
        structure: any_table(),
    };
    let point = change.change_point();
    kani::assume(previous_from.is_none_or(|p| p < point));
    if let Some((first, end)) = previous.table_range() {
        kani::assume(first <= point && point <= end);
    }
    kani::assume(previous.off_boundary(week_start, point).is_none());
    if let Some((first, end)) = change.structure.table_range() {
        kani::assume(first <= from && from < end);
    }
    kani::assume(change.structure.off_boundary(week_start, from).is_none());
    change
}

fn definition(structure: Structure, history: Vec<Change>, week_start: Weekday) -> Definition {
    Definition {
        structure,
        history,
        week_start,
        schemes: Vec::new(),
        default_scheme: 0,
    }
}

/// The segments of the timeline follow on from each other, the years of each
/// follow on from each other, and `year_at` returns the year that contains the
/// date: so every day from the first listed day of the first rule to the last
/// of the last rule is in exactly one fiscal year.
fn check_history<const N: usize>(transitions: [bool; N]) {
    check_history_parts(transitions, true, true);
}

fn check_history_parts<const N: usize>(transitions: [bool; N], years: bool, lookup: bool) {
    let week_start = any_weekday();
    let top = any_table();
    let first_day = top.table_range().map(|(first, _)| first);
    let mut history: Vec<Change> = Vec::with_capacity(N);
    for with_transition in transitions {
        let change = match history.last() {
            None => any_change(&top, None, week_start, with_transition),
            Some(c) => any_change(&c.structure, Some(c.from), week_start, with_transition),
        };
        history.push(change);
    }
    let last_end = history[N - 1].structure.table_range().map(|(_, end)| end);
    let def = definition(top, history, week_start);
    let timeline = Timeline::new(&def);

    let segments = timeline.segments();
    let count = segments.len();
    if years {
        assert!(Some(segments[0].start) == first_day);
        assert!(Some(segments[count - 1].end) == last_end);
        for i in 0..count {
            let segment = &segments[i];
            assert!(segment.first <= segment.last);
            if i + 1 < count {
                assert!(segment.end == segments[i + 1].start);
                assert!(segment.last.0 + 1 == segments[i + 1].first.0);
            }
            // A segment has one or two years: a table lists two.
            assert!(segment.last.0 - segment.first.0 <= 1);
            let (first, last) = (
                timeline.year_in(i, segment.first),
                timeline.year_in(i, segment.last),
            );
            assert!(first.start == segment.start && first.start < first.end);
            assert!(last.end == segment.end && last.start < last.end);
            assert!(segment.first == segment.last || first.end == last.start);
        }
    }
    if lookup {
        let date = any_day();
        let covered = segments[0].start <= date && date < segments[count - 1].end;
        match timeline.year_at(date) {
            Some(fy) => assert!(covered && fy.start <= date && date < fy.end),
            None => assert!(!covered),
        }
    }
    // Their destructors have nothing to do with the property.
    core::mem::forget((timeline, def));
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_a_change_of_rule() {
    check_history([false]);
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_a_transition() {
    check_history([true]);
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_two_changes_of_rule() {
    check_history([false, false]);
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_a_change_of_rule_and_then_a_transition() {
    check_history([false, true]);
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_a_transition_and_then_a_change_of_rule() {
    check_history([true, false]);
}

#[kani::proof]
#[kani::unwind(12)]
fn years_tile_time_across_two_transitions() {
    check_history([true, true]);
}

/// Without a history, a rule's years run from the first that starts on or
/// after 0001-01-02 to the last that ends by 9999-12-30.
fn check_supported_years(rule: Structure) {
    let week_start = any_weekday();
    let def = definition(rule, Vec::new(), week_start);
    let timeline = Timeline::new(&def);
    assert!(timeline.segments().len() == 1);
    let segment = &timeline.segments()[0];
    let lo = segment.first.0;
    let hi = segment.last.0;
    assert!(lo < hi);
    let bounds = |y| def.structure.bounds(week_start, y);
    let first_day = Date::civil(1, 1, 2);
    assert!(bounds(lo - 1).0 < first_day && first_day <= bounds(lo).0);
    assert!(bounds(hi).1 <= Date::MAX && Date::MAX < bounds(hi + 1).1);
    assert!(segment.start == bounds(lo).0 && segment.end == bounds(hi).1);
    core::mem::forget((timeline, def));
}

#[kani::proof]
#[kani::unwind(12)]
fn a_fixed_date_rule_has_every_supported_year() {
    check_fixed_date_years();
}

fn check_fixed_date_years() {
    let (month, day, short_month) = any_fixed_start();
    check_supported_years(Structure::FixedDate(FixedDate {
        month,
        day,
        short_month,
        quarters: vec![12],
        special_periods: 0,
    }));
}

#[kani::proof]
#[kani::unwind(12)]
fn a_week_based_rule_has_every_supported_year() {
    check_week_based_years();
}

fn check_week_based_years() {
    check_supported_years(Structure::WeekBased(WeekBased {
        edge: any_edge(),
        month: any_month(),
        day: any_anchor_day(),
        rule: any_rule(),
        periods: vec![52],
        quarters: vec![1],
        extra_period: 1,
        special_periods: 0,
    }));
}

// A transition is one year from its `start` to the entry's `from`. The period
// proofs cover it: validation makes both days the `month_start_day` of
// `calendar_months`, and the year of a `week_pattern` as long as its weeks.
#[kani::proof]
fn year_in_gives_a_transition_its_fiscal_months() {
    let (start, from) = any_year_dates();
    let day = start.day();
    kani::assume(day <= 28 && from.day() == day);
    let months = month_index(from.year(), from.month()) - month_index(start.year(), start.month());
    let shape = Shape::Transition(TransitionSubdivision::CalendarMonths {
        month_start_day: day,
        quarters: Vec::new(),
    });
    let timeline = one_year(shape, (start, from), months as u32, Weekday::Monday);
    let fy = timeline.year_in(0, Key(0));
    let Division::Months {
        first,
        day: d,
        short_month,
    } = fy.division
    else {
        panic!("not fiscal months");
    };
    assert!(months >= 1 && d == day && short_month.is_none());
    assert!((fy.start, fy.end) == (start, from));
    assert!(fy.start == month_start(d, None, first));
    assert!(fy.end == month_start(d, None, first + months));
}

// Trials: the two halves of the history proofs, and another solver.

#[kani::proof]
#[kani::unwind(12)]
fn trial_change_years() {
    check_history_parts([false], true, false);
}

#[kani::proof]
#[kani::unwind(12)]
fn trial_change_lookup() {
    check_history_parts([false], false, true);
}

#[kani::proof]
#[kani::unwind(12)]
fn trial_transition_years() {
    check_history_parts([true], true, false);
}

#[kani::proof]
#[kani::unwind(12)]
fn trial_transition_lookup() {
    check_history_parts([true], false, true);
}

#[kani::proof]
#[kani::unwind(12)]
#[kani::solver(kissat)]
fn trial_change_kissat() {
    check_history([false]);
}

#[kani::proof]
#[kani::unwind(12)]
#[kani::solver(kissat)]
fn trial_fixed_date_supported_kissat() {
    check_fixed_date_years();
}

#[kani::proof]
#[kani::unwind(12)]
#[kani::solver(kissat)]
fn trial_week_based_supported_kissat() {
    check_week_based_years();
}
