// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The Kani proofs of ADR-0054 that take more than 15 minutes. Pull requests do
//! not run them: `.github/workflows/kani.yml` runs each in a job of its own,
//! weekly and when started by hand, as for a release candidate.

use super::period_proofs::*;
use super::proofs::*;
use super::*;
use crate::definition::FixedDate;

// Part 5 of the proofs of fiscal months. What is assumed about the date and the
// months around it is what two proofs in `period_proofs.rs` show for every date
// and month, not a condition on the input.
#[kani::proof]
#[kani::solver(kissat)]
fn period_of_is_the_fiscal_month_that_contains_the_date() {
    let date = any_day();
    any_year_of_months((any_day(), any_day()), |fy, first, n| {
        let Division::Months {
            day, short_month, ..
        } = fy.division
        else {
            return;
        };
        let index = month_index(date.year(), date.month());
        kani::assume(is_within_its_month(date));
        kani::assume(starts_within_its_month(day, short_month, index - 1));
        kani::assume(starts_within_its_month(day, short_month, index + 1));
        // The date is in the year: from the first month's start to the end of
        // the last one. Months start in order, so this puts its own month there.
        let in_month = |i: i32| {
            month_start(day, short_month, i) <= date && date < month_start(day, short_month, i + 1)
        };
        let own = if in_month(index) { index } else { index - 1 };
        kani::assume(first <= own && own < first + n);
        let found = fy.period_of(date) as i32;
        assert!(1 <= found && found <= n);
        assert!(in_month(first + found - 1));
    });
}

// `year_in` builds the periods that the proofs in `period_proofs.rs` start from.

#[kani::proof]
#[kani::unwind(14)]
fn year_in_gives_a_fixed_date_year_its_fiscal_months() {
    let (month, day, short_month) = any_fixed_start();
    let y = any_year();
    let rule = Structure::FixedDate(FixedDate {
        month,
        day,
        short_month,
        quarters: Vec::new(),
        special_periods: 0,
    });
    let timeline = one_year_of_rule(rule, y, Weekday::Monday);
    let fy = timeline.year_in(0, Key(0));
    let Division::Months {
        first,
        day: d,
        short_month: s,
    } = fy.division
    else {
        panic!("not fiscal months");
    };
    assert!(d == day && s == short_month);
    assert!(fy.start == month_start(d, s, first));
    assert!(fy.end == month_start(d, s, first + 12));
    core::mem::forget(timeline);
}

// The other starts are those that `conflict_errors` checks: both call
// `anchored_starts` with the year's first day.
#[kani::proof]
#[kani::unwind(14)]
fn year_in_starts_the_first_anchored_period_with_the_year() {
    let rule = Structure::Anchored(AnchoredYear {
        edge: any_edge(),
        month: any_month(),
        day: any_anchor_day(),
        rule: any_rule(),
        months: Vec::from(core::array::from_fn::<u32, MAX_ANCHORED, _>(|_| {
            any_month()
        })),
        anchor_day: any_anchor_day(),
        anchor_rule: any_rule(),
        quarters: Vec::new(),
        special_periods: 0,
    });
    let timeline = one_year_of_rule(rule, any_year(), any_weekday());
    let fy = timeline.year_in(0, Key(0));
    let Division::Anchored { starts } = fy.division else {
        panic!("not anchored periods");
    };
    assert!(starts[0] == fy.start);
    core::mem::forget(timeline);
}

// `stub_errors` checks this year and this anchor.
#[kani::proof]
#[kani::unwind(6)]
#[kani::solver(kissat)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn year_in_ends_the_first_stub_period_at_the_anchor() {
    check_stub_year(|fy, _, s, week_start| {
        let Division::Stub { grid, .. } = fy.division else {
            panic!("not a stub year");
        };
        let anchor = stub_anchor(s, week_start, fy.start);
        assert!(grid.add(7 * s.periods[0] as i32) == anchor.add(1));
    });
}
