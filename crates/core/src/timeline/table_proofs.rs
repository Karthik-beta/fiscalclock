// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of `table` years and periods (K6 of ADR-0054), for tables of up
//! to `MAX_LISTED` boundaries. Run by `.github/workflows/kani.yml`.

use alloc::vec;

use super::period_proofs::*;
use super::proofs::*;
use super::*;

/// The most boundaries in a table: 26 years or periods.
const MAX_LISTED: usize = 27;

/// The `boundaries` of any valid table, in the first `len` entries: 2 to
/// `MAX_LISTED` dates that increase, from 0001-01-02 to 9999-12-31.
fn any_boundaries() -> ([Date; MAX_LISTED], usize) {
    let dates: [Date; MAX_LISTED] = core::array::from_fn(|_| any_day());
    let len: usize = kani::any_where(|n| (2..=MAX_LISTED).contains(n));
    for i in 1..MAX_LISTED {
        kani::assume(i >= len || dates[i - 1] < dates[i]);
    }
    kani::assume(Date::civil(1, 1, 2) <= dates[0] && dates[len - 1] <= Date::MAX);
    (dates, len)
}

fn list(dates: [Date; MAX_LISTED], len: usize) -> Vec<Date> {
    let mut list = Vec::from(dates);
    list.truncate(len);
    list
}

#[kani::proof]
#[kani::unwind(28)]
fn listed_years_tile_the_table_and_key_of_is_the_only_one_that_contains_the_date() {
    let (dates, len) = any_boundaries();
    let (first_day, end_of_table) = (dates[0], dates[len - 1]);
    let years = len as i32 - 1;
    let (rule, week_start) = (YearRule::Table(list(dates, len)), any_weekday());
    let y: i32 = kani::any_where(|y| (0..years).contains(y));
    let (start, end) = rule.bounds(week_start, y);
    assert!(start < end);
    if y == 0 {
        assert!(start == first_day);
    } else {
        assert!(start == rule.bounds(week_start, y - 1).1);
    }
    if y == years - 1 {
        assert!(end == end_of_table);
    }
    let date = any_day();
    let found = rule.key_of(week_start, date);
    assert!((0..years).contains(&found) == (first_day <= date && date < end_of_table));
    assert!((start <= date && date < end) == (y == found));
}

// Listed periods, in two parts, because one proof of both did not finish in 15
// minutes: `year_in` gives a year the boundaries from its first day to its
// end, and the periods between any boundaries that increase tile the year.
//
// Validation (`SUBDIVISION_YEAR_MISMATCH`, `QUARTERS_SUM_MISMATCH`) checks that
// every year starts and ends on listed days, with as many periods between them
// as `quarters` has. `year_in` takes only the first day from the `year` block,
// so listing this one year there stands for every kind of year.
#[kani::proof]
#[kani::unwind(28)]
fn year_in_gives_a_year_the_boundaries_from_its_first_day_to_its_end() {
    let (dates, len) = any_boundaries();
    let first: usize = kani::any_where(|n| *n < len);
    let end: usize = kani::any_where(|n| first < *n && *n < len);
    let rule = Structure::Tabled(Tabled {
        year: YearRule::Table(vec![dates[first], dates[end]]),
        boundaries: list(dates, len),
        quarters: Vec::new(),
    });
    let shape = Shape::Rule {
        rule,
        first_rule_key: 0,
    };
    let periods = (end - first) as u32;
    let timeline = one_year(shape, (Date::MIN, Date::MIN), periods, Weekday::Monday);
    let fy = timeline.year_in(0, Key(0));
    let Division::Table { starts } = fy.division else {
        panic!("not listed periods");
    };
    assert!((fy.start, fy.end) == (dates[first], dates[end]));
    assert!(starts.len() == periods as usize + 1);
    let k: usize = kani::any_where(|k| *k < starts.len());
    assert!(starts[k] == dates[first + k]);
    core::mem::forget(timeline);
}

fn check_listed_periods(check: impl Fn(&FiscalYear<'_>)) {
    let (dates, len) = any_boundaries();
    let division = Division::Table {
        starts: &dates[..len],
    };
    check(&year_of_periods(
        (dates[0], dates[len - 1]),
        &[0, len as u32 - 1],
        division,
    ));
}

#[kani::proof]
#[kani::unwind(28)]
fn listed_periods_tile_the_year() {
    check_listed_periods(check_periods_tile);
}

#[kani::proof]
#[kani::unwind(28)]
fn period_of_is_the_only_listed_period_that_contains_the_date() {
    check_listed_periods(check_period_of);
}

#[kani::proof]
#[kani::unwind(28)]
#[kani::solver(kissat)]
fn trial_period_of_listed_kissat() {
    check_listed_periods(check_period_of);
}
