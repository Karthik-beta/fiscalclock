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

/// The `boundaries` of any valid table: 2 to `MAX_LISTED` dates that increase,
/// from 0001-01-02 to 9999-12-31.
fn any_boundaries() -> Vec<Date> {
    let dates: [Date; MAX_LISTED] = core::array::from_fn(|_| any_day());
    let len: usize = kani::any_where(|n| (2..=MAX_LISTED).contains(n));
    for i in 1..MAX_LISTED {
        kani::assume(i >= len || dates[i - 1] < dates[i]);
    }
    kani::assume(Date::civil(1, 1, 2) <= dates[0] && dates[len - 1] <= Date::MAX);
    let mut list = Vec::from(dates);
    list.truncate(len);
    list
}

#[kani::proof]
#[kani::unwind(28)]
fn listed_years_tile_the_table_and_key_of_is_the_only_one_that_contains_the_date() {
    let list = any_boundaries();
    let (first_day, end_of_table) = (list[0], list[list.len() - 1]);
    let years = list.len() as i32 - 1;
    let (rule, week_start) = (YearRule::Table(list), any_weekday());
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

/// Any fiscal year with listed periods, as `year_in` makes it. Validation
/// (`SUBDIVISION_YEAR_MISMATCH`, `QUARTERS_SUM_MISMATCH`) checks that the year
/// starts and ends on listed days with as many periods between them as
/// `quarters` has. `year_in` reads only the first day from the `year` block, so
/// listing this one year there stands for every kind of year.
fn check_listed_periods(check: impl Fn(&FiscalYear<'_>)) {
    let boundaries = any_boundaries();
    let first: usize = kani::any_where(|n| *n < boundaries.len());
    let end: usize = kani::any_where(|n| first < *n && *n < boundaries.len());
    let year = YearRule::Table(vec![boundaries[first], boundaries[end]]);
    let rule = Structure::Tabled(Tabled {
        year,
        boundaries,
        quarters: Vec::new(),
    });
    let shape = Shape::Rule {
        rule,
        first_rule_key: 0,
    };
    let periods = (end - first) as u32;
    let timeline = one_year(shape, (Date::MIN, Date::MIN), periods, any_weekday());
    check(&timeline.year_in(0, Key(0)));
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
