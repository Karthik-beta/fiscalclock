// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the periods and quarters of a fiscal year (K5 of ADR-0054).
//! Run by `.github/workflows/kani.yml`.
//!
//! A period proof takes any year whose `Division` meets the conditions that
//! validation and the year's own arithmetic guarantee, which each one states.
//! The `year_in_…` proofs, here and in `slow_proofs.rs`, show that
//! `Timeline::year_in` builds the division from the definition in the way those
//! conditions say.

use alloc::vec;

use super::proofs::*;
use super::*;
use crate::definition::WeekBased;

/// More weeks than there are between the first and the last supported date.
const MAX_WEEKS: u32 = 521_723;

pub(super) fn any_edge() -> Edge {
    if kani::any() { Edge::End } else { Edge::Start }
}

/// Running totals `[0, a, a + b, …]` of 1 to 13 positive sizes with a sum of
/// at most `max`, in the first `n + 1` entries. Every rule has 4, 12 or 13
/// periods and no more quarters than periods; only a transition can have more.
fn any_running_totals(max: u32) -> ([u32; 14], usize) {
    let totals: [u32; 14] = kani::any();
    let n: usize = kani::any_where(|n| (1..=13).contains(n));
    kani::assume(totals[0] == 0 && totals[n] <= max);
    for i in 1..14 {
        kani::assume(i > n || totals[i - 1] < totals[i]);
    }
    (totals, n)
}

/// A year of the periods that `quarter_totals` and `division` give.
pub(super) fn year_of_periods<'a>(
    dates: (Date, Date),
    quarter_totals: &'a [u32],
    division: Division<'a>,
) -> FiscalYear<'a> {
    FiscalYear {
        quarter_totals,
        division,
        ..year_with_weeks(dates, Weekday::Monday)
    }
}

/// Period 1 starts with the year, each later one starts where the one before
/// it ends, none is empty, and the last one ends with the year. So the periods
/// tile the year, and no two share a day.
pub(super) fn check_periods_tile(fy: &FiscalYear<'_>) {
    let n = fy.count(Level::Period);
    let k: u32 = kani::any_where(|k| (1..=n).contains(k));
    let (start, end) = fy.period_bounds(k);
    assert!(start < end);
    if k == 1 {
        assert!(start == fy.start);
    } else {
        assert!(start == fy.period_bounds(k - 1).1);
    }
    if k == n {
        assert!(end == fy.end);
    }
}

/// `period_of` returns the only period that contains the date.
pub(super) fn check_period_of(fy: &FiscalYear<'_>) {
    let n = fy.count(Level::Period);
    let date = any_day();
    kani::assume(fy.start <= date && date < fy.end);
    let k: u32 = kani::any_where(|k| (1..=n).contains(k));
    let found = fy.period_of(date);
    assert!(1 <= found && found <= n);
    let (start, end) = fy.period_bounds(k);
    assert!((start <= date && date < end) == (k == found));
}

// Fiscal months. The number of months is not bounded, so these proofs cover
// `calendar_months` transitions as well as the 12 periods of a rule. One proof
// over whole years did not finish in 15 minutes, so they are in parts:
//
// 1. each fiscal month starts before the next one;
// 2. period k starts with fiscal month k and ends where the next one starts, and
//    the last one ends with the year, which is where the month after it starts;
// 3. a fiscal month starts within its calendar month, or on the first day of
//    the next one;
// 4. a date is within its calendar month;
// 5. from 3 and 4, `period_of` returns the fiscal month that contains the date. This one
//    is in `slow_proofs.rs`.
//
// 1 and 2 make the periods tile the year, so the one in 5 is the only one.

fn any_month_index() -> i32 {
    month_index(any_year(), any_month())
}

fn first_of_month(index: i32) -> Date {
    Date::civil(index.div_euclid(12), index.rem_euclid(12) as u32 + 1, 1)
}

#[kani::proof]
fn fiscal_months_start_in_order() {
    let (_, day, short_month) = any_fixed_start();
    let index = any_month_index();
    assert!(month_start(day, short_month, index) < month_start(day, short_month, index + 1));
}

/// Any year of `n` fiscal months from month `first` on.
pub(super) fn any_year_of_months(dates: (Date, Date), check: impl Fn(&FiscalYear<'_>, i32, i32)) {
    let (_, day, short_month) = any_fixed_start();
    let first = any_month_index();
    let n: i32 = kani::any_where(|n| (1..=120_120).contains(n));
    let division = Division::Months {
        first,
        day,
        short_month,
    };
    check(&year_of_periods(dates, &[0, n as u32], division), first, n);
}

#[kani::proof]
fn periods_of_months_run_from_one_month_start_to_the_next() {
    any_year_of_months((Date::MIN, any_day()), |fy, first, n| {
        let Division::Months {
            day, short_month, ..
        } = fy.division
        else {
            return;
        };
        let k: i32 = kani::any_where(|k| (1..=n).contains(k));
        kani::assume(first + k <= month_index(10_005, 12));
        let (start, end) = fy.period_bounds(k as u32);
        assert!(start == month_start(day, short_month, first + k - 1));
        if k == n {
            assert!(end == fy.end);
        } else {
            assert!(end == month_start(day, short_month, first + k));
        }
    });
}

pub(super) fn starts_within_its_month(
    day: u32,
    short_month: Option<ShortMonth>,
    index: i32,
) -> bool {
    let start = month_start(day, short_month, index);
    first_of_month(index) <= start && start <= first_of_month(index + 1)
}

#[kani::proof]
fn fiscal_months_start_within_their_calendar_month_or_right_after_it() {
    let (_, day, short_month) = any_fixed_start();
    assert!(starts_within_its_month(day, short_month, any_month_index()));
}

pub(super) fn is_within_its_month(date: Date) -> bool {
    let index = month_index(date.year(), date.month());
    first_of_month(index) <= date && date < first_of_month(index + 1)
}

#[kani::proof]
fn every_date_is_within_its_calendar_month() {
    assert!(is_within_its_month(any_day()));
}

/// A timeline of one year with `shape`, to look at what `year_in` makes of it.
/// `year_in` takes a rule's bounds from the rule, so `dates` is for transitions.
pub(super) fn one_year(
    shape: Shape,
    dates: (Date, Date),
    periods: u32,
    week_start: Weekday,
) -> Timeline {
    Timeline {
        week_start,
        segments: vec![Segment {
            source: Source::TopLevel,
            first: Key(0),
            last: Key(0),
            start: dates.0,
            end: dates.1,
            shape,
            totals: Totals {
                quarters: vec![0, periods],
                weeks: vec![0],
            },
        }],
    }
}

pub(super) fn one_year_of_rule(
    rule: Structure,
    first_rule_key: i32,
    week_start: Weekday,
) -> Timeline {
    let shape = Shape::Rule {
        rule,
        first_rule_key,
    };
    one_year(shape, (Date::MIN, Date::MIN), 12, week_start)
}

// Runs of weeks. The year is `7 * total` days, or 7 more with an extra week,
// which a week-based year has exactly when it is 371 days long: it has 364 or
// 371 days, and its periods have 52 weeks. A `week_pattern` transition has
// whole weeks and no extra one.

fn check_week_pattern(check: impl Fn(&FiscalYear<'_>)) {
    let (totals, n) = any_running_totals(MAX_WEEKS);
    let has_extra: bool = kani::any();
    let start = any_day();
    let end = start.add(7 * (totals[n] + u32::from(has_extra)) as i32);
    kani::assume(Date::MIN <= start && end <= Date::MAX);
    let division = Division::Weeks {
        week_totals: &totals[..=n],
        extra_period: Some(kani::any_where(|k| (1..=n as u32).contains(k))),
        has_extra,
    };
    check(&year_of_periods((start, end), &[0, n as u32], division));
}

#[kani::proof]
#[kani::unwind(15)]
fn week_pattern_periods_tile_the_year() {
    check_week_pattern(check_periods_tile);
}

#[kani::proof]
#[kani::unwind(15)]
fn period_of_is_the_only_week_pattern_period_that_contains_the_date() {
    check_week_pattern(check_period_of);
}

#[kani::proof]
#[kani::unwind(14)]
fn year_in_gives_a_371_day_week_based_year_its_extra_week() {
    let extra: u32 = kani::any();
    let rule = Structure::WeekBased(WeekBased {
        edge: any_edge(),
        month: any_month(),
        day: any_anchor_day(),
        rule: any_rule(),
        periods: Vec::new(),
        quarters: Vec::new(),
        extra_period: extra,
        special_periods: 0,
    });
    let timeline = one_year_of_rule(rule, any_year(), any_weekday());
    let fy = timeline.year_in(0, Key(0));
    let Division::Weeks {
        extra_period,
        has_extra,
        ..
    } = fy.division
    else {
        panic!("not runs of weeks");
    };
    assert!(extra_period == Some(extra));
    assert!(has_extra == (fy.start.days_until(fy.end) == 371));
    core::mem::forget(timeline);
}

// Stub years. Validation (`STUB_OUT_OF_BOUNDS`) checks in every supported year
// that period 1, which ends where the anchor says, and the last period, which
// starts at the end of the whole weeks after that, are not empty.

fn check_stub(check: impl Fn(&FiscalYear<'_>)) {
    let (totals, n) = any_running_totals(MAX_WEEKS);
    kani::assume(n >= 2);
    let (start, end) = any_year_dates();
    let grid = any_day();
    kani::assume(start < grid.add(7 * totals[1] as i32));
    kani::assume(grid.add(7 * totals[n - 1] as i32) < end);
    let division = Division::Stub {
        week_totals: &totals[..=n],
        grid,
    };
    check(&year_of_periods((start, end), &[0, n as u32], division));
}

#[kani::proof]
#[kani::unwind(15)]
fn stub_year_periods_tile_the_year() {
    check_stub(check_periods_tile);
}

#[kani::proof]
#[kani::unwind(15)]
#[kani::solver(kissat)]
fn period_of_is_the_only_stub_year_period_that_contains_the_date() {
    check_stub(check_period_of);
}

// `year_in` builds a stub year from its bounds and from its anchor, the ones that
// `stub_errors` checks. One proof of both did not finish in 160 minutes, so there
// is one for each.

// Stand-ins for the code of other rules. They panic, so a proof fails if its
// input can reach them.

pub(super) fn no_week_bounds(_: (Edge, u32, AnchorDay, Rule), _: Weekday, _: i32) -> (Date, Date) {
    unreachable!()
}

pub(super) fn no_anchored_starts(
    _: &AnchoredYear,
    _: Weekday,
    _: Date,
) -> [Date; MAX_ANCHORED + 1] {
    unreachable!()
}

/// Any date that `stub_anchor` could give, from 20 days before `start` to more
/// than a year after it. `special_periods` picks it, as nothing here depends on it.
fn any_anchor(s: &StubYear, week_start: Weekday, start: Date) -> Date {
    start.add(s.special_periods as i32 - 20 + week_start.index() as i32)
}

fn check_stub_year(check: impl Fn(&FiscalYear<'_>, i32, &StubYear, Weekday)) {
    let (month, day, short_month) = any_fixed_start();
    let (y, week_start) = (any_year(), any_weekday());
    let weeks: u32 = kani::any_where(|n| (1..=52).contains(n));
    let (anchor_month, anchor_day, anchor_rule) = (any_month(), any_anchor_day(), any_rule());
    let special_periods = kani::any_where(|n| *n <= 420);
    let stub = || StubYear {
        month,
        day,
        short_month,
        anchor_month,
        anchor_day,
        anchor_rule,
        periods: vec![weeks],
        quarters: Vec::new(),
        special_periods,
    };
    let timeline = one_year_of_rule(Structure::Stub(stub()), y, week_start);
    let rule = stub();
    check(&timeline.year_in(0, Key(0)), y, &rule, week_start);
    core::mem::forget((timeline, rule));
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::solver(kissat)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn year_in_gives_a_stub_year_its_first_and_last_day() {
    check_stub_year(|fy, y, s, _| {
        assert!((fy.start, fy.end) == fixed_bounds(s.month, s.day, s.short_month, y));
    });
}

// `stub_anchor` is `any_anchor` here, both in `year_in` and in the assertion.
#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(stub_anchor, any_anchor)]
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

// Anchored periods. Validation (`RULE_CONFLICT`) checks in every supported year
// that the period starts increase and that the last period ends with the year.

fn check_anchored(check: impl Fn(&FiscalYear<'_>)) {
    let starts: [Date; MAX_ANCHORED + 1] = core::array::from_fn(|_| any_day());
    let n: usize = kani::any_where(|n| (1..=MAX_ANCHORED).contains(n));
    for i in 1..=MAX_ANCHORED {
        kani::assume(i > n || starts[i - 1] < starts[i]);
    }
    let division = Division::Anchored { starts };
    check(&year_of_periods(
        (starts[0], starts[n]),
        &[0, n as u32],
        division,
    ));
}

#[kani::proof]
#[kani::unwind(15)]
fn anchored_periods_tile_the_year() {
    check_anchored(check_periods_tile);
}

#[kani::proof]
#[kani::unwind(15)]
fn period_of_is_the_only_anchored_period_that_contains_the_date() {
    check_anchored(check_period_of);
}

// Quarters are runs of periods, so they need no dates. `running_totals` gives
// the totals that the proofs above and this one start from.

#[kani::proof]
#[kani::unwind(15)]
fn quarters_tile_the_periods_and_quarter_of_period_is_the_only_one_that_contains_it() {
    let (totals, quarters) = any_running_totals(MAX_WEEKS);
    let fy = year_of_periods(
        (Date::MIN, Date::MAX),
        &totals[..=quarters],
        Division::Table { starts: &[] },
    );
    let (n, last) = (fy.count(Level::Period), fy.count(Level::Quarter));
    let q: u32 = kani::any_where(|q| (1..=last).contains(q));
    let (first_period, last_period) = fy.quarter_periods(q);
    assert!(first_period <= last_period);
    if q == 1 {
        assert!(first_period == 1);
    } else {
        assert!(first_period == fy.quarter_periods(q - 1).1 + 1);
    }
    if q == last {
        assert!(last_period == n);
    }
    let k: u32 = kani::any_where(|k| (1..=n).contains(k));
    let found = fy.quarter_of_period(k);
    assert!(1 <= found && found <= last);
    assert!((first_period <= k && k <= last_period) == (q == found));
}

#[kani::proof]
#[kani::unwind(15)]
fn running_totals_are_the_sums_of_the_first_sizes() {
    let sizes: [u32; 13] = core::array::from_fn(|_| kani::any_where(|n| *n <= MAX_WEEKS));
    let n: usize = kani::any_where(|n| (1..=13).contains(n));
    let totals = running_totals(&sizes[..n]);
    assert!(totals.len() == n + 1 && totals[0] == 0);
    let k: usize = kani::any_where(|k| (1..=n).contains(k));
    assert!(totals[k] == totals[k - 1] + sizes[k - 1]);
}
