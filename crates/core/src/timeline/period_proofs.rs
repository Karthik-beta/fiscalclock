// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the periods and quarters of a fiscal year (K5 of ADR-0054).
//! Run by `.github/workflows/kani.yml`.
//!
//! A period proof takes any year whose `Division` meets the conditions that
//! validation and the year's own arithmetic guarantee, which each one states.
//! The `year_in_…` proofs show that `Timeline::year_in` builds the division
//! from the definition in the way those conditions say.

use alloc::vec;

use super::proofs::*;
use super::*;
use crate::definition::{FixedDate, WeekBased};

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
// 5. from 3 and 4, `period_of` returns the fiscal month that contains the date.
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
fn any_year_of_months(dates: (Date, Date), check: impl Fn(&FiscalYear<'_>, i32, i32)) {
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

fn starts_within_its_month(day: u32, short_month: Option<ShortMonth>, index: i32) -> bool {
    let start = month_start(day, short_month, index);
    first_of_month(index) <= start && start <= first_of_month(index + 1)
}

#[kani::proof]
fn fiscal_months_start_within_their_calendar_month_or_right_after_it() {
    let (_, day, short_month) = any_fixed_start();
    assert!(starts_within_its_month(day, short_month, any_month_index()));
}

fn is_within_its_month(date: Date) -> bool {
    let index = month_index(date.year(), date.month());
    first_of_month(index) <= date && date < first_of_month(index + 1)
}

#[kani::proof]
fn every_date_is_within_its_calendar_month() {
    assert!(is_within_its_month(any_day()));
}

// What is assumed about the date and the months around it is what the two
// proofs above show for every date and month, not a condition on the input.
#[kani::proof]
fn period_of_is_the_fiscal_month_that_contains_the_date() {
    check_period_of_months();
}

fn check_period_of_months() {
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

fn one_year_of_rule(rule: Structure, first_rule_key: i32, week_start: Weekday) -> Timeline {
    let shape = Shape::Rule {
        rule,
        first_rule_key,
    };
    one_year(shape, (Date::MIN, Date::MIN), 12, week_start)
}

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
fn period_of_is_the_only_stub_year_period_that_contains_the_date() {
    check_stub(check_period_of);
}

// `stub_errors` checks this year and this anchor.
#[kani::proof]
#[kani::unwind(14)]
fn year_in_ends_the_first_stub_period_at_the_anchor() {
    let (month, day, short_month) = any_fixed_start();
    let (y, week_start) = (any_year(), any_weekday());
    let weeks: u32 = kani::any_where(|n| (1..=52).contains(n));
    let (anchor_month, anchor_day, anchor_rule) = (any_month(), any_anchor_day(), any_rule());
    let stub = || StubYear {
        month,
        day,
        short_month,
        anchor_month,
        anchor_day,
        anchor_rule,
        periods: vec![weeks],
        quarters: Vec::new(),
        special_periods: 0,
    };
    let timeline = one_year_of_rule(Structure::Stub(stub()), y, week_start);
    let fy = timeline.year_in(0, Key(0));
    let Division::Stub { grid, .. } = fy.division else {
        panic!("not a stub year");
    };
    assert!((fy.start, fy.end) == fixed_bounds(month, day, short_month, y));
    assert!(grid.add(7 * weeks as i32) == stub_anchor(&stub(), week_start, fy.start).add(1));
    core::mem::forget(timeline);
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

// Trials: the same property with another solver, and in two steps.

fn check_period_of_contains(fy: &FiscalYear<'_>) {
    let n = fy.count(Level::Period);
    let date = any_day();
    kani::assume(fy.start <= date && date < fy.end);
    let found = fy.period_of(date);
    assert!(1 <= found && found <= n);
    let (start, end) = fy.period_bounds(found);
    assert!(start <= date && date < end);
}

#[kani::proof]
#[kani::unwind(15)]
#[kani::solver(kissat)]
fn trial_stub_period_of_kissat() {
    check_stub(check_period_of);
}

#[kani::proof]
#[kani::unwind(15)]
fn trial_stub_contains() {
    check_stub(check_period_of_contains);
}

#[kani::proof]
#[kani::unwind(15)]
#[kani::solver(kissat)]
fn trial_weeks_period_of_kissat() {
    check_week_pattern(check_period_of);
}

#[kani::proof]
#[kani::unwind(15)]
fn trial_weeks_contains() {
    check_week_pattern(check_period_of_contains);
}

/// The one year that `year_in` makes of a `fixed_date` rule, to check in parts.
fn with_fixed_date_year(check: impl Fn(&FiscalYear<'_>, (i32, u32, u32, Option<ShortMonth>))) {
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
    check(&timeline.year_in(0, Key(0)), (y, month, day, short_month));
    core::mem::forget(timeline);
}

#[kani::proof]
#[kani::unwind(14)]
fn trial_year_in_fixed_date_division() {
    with_fixed_date_year(|fy, (y, month, day, short_month)| {
        let Division::Months {
            first,
            day: d,
            short_month: s,
        } = fy.division
        else {
            panic!("not fiscal months");
        };
        assert!((first, d, s) == (month_index(y, month), day, short_month));
        assert!(first + 12 == month_index(y + 1, month));
    });
}

#[kani::proof]
#[kani::unwind(14)]
fn trial_year_in_fixed_date_bounds() {
    with_fixed_date_year(|fy, (y, month, day, short_month)| {
        assert!((fy.start, fy.end) == fixed_bounds(month, day, short_month, y));
    });
}

#[kani::proof]
#[kani::solver(kissat)]
fn trial_period_of_fiscal_month_kissat() {
    check_period_of_months();
}

/// The one year that `year_in` makes of a `stub` rule, to check in parts.
fn with_stub_year(check: impl Fn(&FiscalYear<'_>, (Date, Date), &StubYear, Weekday)) {
    let (month, day, short_month) = any_fixed_start();
    let (y, week_start) = (any_year(), any_weekday());
    let weeks: u32 = kani::any_where(|n| (1..=52).contains(n));
    let (anchor_month, anchor_day, anchor_rule) = (any_month(), any_anchor_day(), any_rule());
    let stub = || StubYear {
        month,
        day,
        short_month,
        anchor_month,
        anchor_day,
        anchor_rule,
        periods: vec![weeks],
        quarters: Vec::new(),
        special_periods: 0,
    };
    let timeline = one_year_of_rule(Structure::Stub(stub()), y, week_start);
    let fy = timeline.year_in(0, Key(0));
    let rule = stub();
    let bounds = fixed_bounds(month, day, short_month, y);
    check(&fy, bounds, &rule, week_start);
    core::mem::forget((timeline, rule));
}

fn check_stub_bounds(fy: &FiscalYear<'_>, bounds: (Date, Date), _: &StubYear, _: Weekday) {
    assert!((fy.start, fy.end) == bounds);
}

fn check_stub_grid(fy: &FiscalYear<'_>, _: (Date, Date), stub: &StubYear, week_start: Weekday) {
    let Division::Stub { grid, .. } = fy.division else {
        panic!("not a stub year");
    };
    assert!(grid.add(7 * stub.periods[0] as i32) == stub_anchor(stub, week_start, fy.start).add(1));
}

#[kani::proof]
#[kani::unwind(14)]
fn trial_year_in_stub_bounds() {
    with_stub_year(check_stub_bounds);
}

#[kani::proof]
#[kani::unwind(14)]
fn trial_year_in_stub_grid() {
    with_stub_year(check_stub_grid);
}

#[kani::proof]
#[kani::unwind(14)]
#[kani::solver(kissat)]
fn trial_year_in_stub_bounds_kissat() {
    with_stub_year(check_stub_bounds);
}

#[kani::proof]
#[kani::unwind(14)]
#[kani::solver(kissat)]
fn trial_year_in_stub_grid_kissat() {
    with_stub_year(check_stub_grid);
}

#[kani::proof]
#[kani::unwind(14)]
#[kani::solver(kissat)]
fn trial_year_in_stub_kissat() {
    with_stub_year(|fy, bounds, stub, week_start| {
        check_stub_bounds(fy, bounds, stub, week_start);
        check_stub_grid(fy, bounds, stub, week_start);
    });
}

/// Any date at all: `special_periods`, which `year_in` does not use for the grid,
/// says how far it is from `start`.
fn any_anchor(s: &StubYear, week_start: Weekday, start: Date) -> Date {
    start.add(s.special_periods as i32 + week_start.index() as i32)
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(stub_anchor, any_anchor)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_year_in_stub_grid_of_any_anchor() {
    let (month, day, short_month) = any_fixed_start();
    let week_start = any_weekday();
    let weeks: u32 = kani::any_where(|n| (1..=52).contains(n));
    let stub = StubYear {
        month,
        day,
        short_month,
        anchor_month: any_month(),
        anchor_day: any_anchor_day(),
        anchor_rule: any_rule(),
        periods: vec![weeks],
        quarters: Vec::new(),
        special_periods: kani::any_where(|n| *n <= 400),
    };
    let special = stub.special_periods;
    let timeline = one_year_of_rule(Structure::Stub(stub), any_year(), week_start);
    let fy = timeline.year_in(0, Key(0));
    let Division::Stub { grid, .. } = fy.division else {
        panic!("not a stub year");
    };
    let anchor = fy.start.add(special as i32 + week_start.index() as i32);
    assert!(grid.add(7 * weeks as i32) == anchor.add(1));
    core::mem::forget(timeline);
}

fn no_week_bounds(_: (Edge, u32, AnchorDay, Rule), _: Weekday, _: i32) -> (Date, Date) {
    unreachable!()
}

fn no_anchored_starts(_: &AnchoredYear, _: Weekday, _: Date) -> [Date; MAX_ANCHORED + 1] {
    unreachable!()
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_small_stub_bounds() {
    with_stub_year(check_stub_bounds);
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_small_stub_grid() {
    with_stub_year(check_stub_grid);
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::solver(kissat)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_small_stub_bounds_kissat() {
    with_stub_year(check_stub_bounds);
}

/// Different dates for different arguments, to see which ones `year_in` passes.
fn dates_that_name_the_arguments(
    month: u32,
    day: u32,
    short_month: Option<ShortMonth>,
    y: i32,
) -> (Date, Date) {
    let short_month = match short_month {
        None => 0,
        Some(ShortMonth::Clamp) => 1,
        Some(ShortMonth::Next) => 2,
    };
    let month = month_index(y + 4, month) * 31 + day as i32 - 1;
    let start = Date::MIN.add(month * 3 + short_month);
    (start, start.add(1))
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::stub(fixed_bounds, dates_that_name_the_arguments)]
#[kani::stub(stub_anchor, any_anchor)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_named_stub_bounds() {
    with_stub_year(check_stub_bounds);
}

#[kani::proof]
#[kani::unwind(6)]
#[kani::solver(kissat)]
#[kani::stub(week_bounds, no_week_bounds)]
#[kani::stub(anchored_starts, no_anchored_starts)]
fn trial_small_stub_grid_kissat() {
    with_stub_year(check_stub_grid);
}
