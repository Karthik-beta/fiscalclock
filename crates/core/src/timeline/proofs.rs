// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the year boundaries and weeks in `timeline.rs` (ADR-0054). Run
//! by `.github/workflows/kani.yml`. The properties are those of
//! `spec/definition-v1.md`, for every rule that validation accepts.
//!
//! The harnesses marked `should_panic` are negative controls: each runs the
//! assertions of the proof above it with one thing made wrong, and passes only
//! if Kani finds an input for which an assertion fails. They show that the
//! assumptions leave inputs to check and that the assertions can fail.

use super::*;

/// Any rule key whose boundaries the core computes: the supported years, and
/// the few on either side that `Timeline::new` and `search_key` look at.
pub(super) fn any_year() -> i32 {
    let y: i32 = kani::any();
    kani::assume((-4..=10_004).contains(&y));
    y
}

pub(super) fn any_month() -> u32 {
    let month: u32 = kani::any();
    kani::assume((1..=12).contains(&month));
    month
}

pub(super) fn any_weekday() -> Weekday {
    let i: u32 = kani::any();
    kani::assume(i < 7);
    Weekday::from_index(i)
}

/// `start.month`, `start.day` and `short_month` of any valid `fixed_date`
/// year: `short_month` is present exactly when the day is 29 or later.
pub(super) fn any_fixed_start() -> (u32, u32, Option<ShortMonth>) {
    let day: u32 = kani::any();
    kani::assume((1..=31).contains(&day));
    let short_month = if day <= 28 {
        None
    } else if kani::any() {
        Some(ShortMonth::Clamp)
    } else {
        Some(ShortMonth::Next)
    };
    (any_month(), day, short_month)
}

pub(super) fn any_anchor_day() -> AnchorDay {
    if kani::any() {
        return AnchorDay::Last;
    }
    let d: u32 = kani::any();
    kani::assume((1..=28).contains(&d));
    AnchorDay::Day(d)
}

pub(super) fn any_rule() -> Rule {
    match kani::any::<u8>() {
        0 => Rule::Last,
        1 => Rule::First,
        _ => Rule::Nearest,
    }
}

/// Any day from the first of `any_year` to the last, and some beyond.
pub(super) fn any_day() -> Date {
    let days: i32 = kani::any();
    kani::assume((-2_000..=3_660_000).contains(&days));
    Date::MIN.add(days)
}

// The proofs in `date/proofs.rs` cover the supported years. This extends
// `Date::civil` to the extra years of `any_year`.
#[kani::proof]
fn civil_dates_are_consecutive_in_every_year_used() {
    let (y, m, d): (i32, u32, u32) = (any_year(), any_month(), kani::any());
    kani::assume(1 <= d && d <= days_in_month(y, m));
    let next = if d < days_in_month(y, m) {
        Date::civil(y, m, d + 1)
    } else if m < 12 {
        Date::civil(y, m + 1, 1)
    } else {
        Date::civil(y + 1, 1, 1)
    };
    assert!(Date::civil(y, m, d).add(1) == next);
}

#[kani::proof]
fn fixed_date_years_have_365_or_366_days() {
    let (month, day, short_month) = any_fixed_start();
    let (start, end) = fixed_bounds(month, day, short_month, any_year());
    assert!(matches!(start.days_until(end), 365 | 366));
}

// Consecutive years meet by construction: `fixed_bounds(y).1` and
// `week_bounds(y).1` are the same expression as the next year's start.
//
// The week-based proof is split, because one over whole years did not finish
// in 25 minutes. Its parts are the target, the weekday picked from any
// target, and the distance between two picks. `week_boundary` only joins the
// first two, and `week_bounds` adds the same number of days to both its ends.

#[kani::proof]
fn anchor_targets_are_the_day_named_in_the_month() {
    let (y, month, day) = (any_year(), any_month(), any_anchor_day());
    let target = anchor_target(y, month, day);
    match day {
        AnchorDay::Day(d) => assert!(target == Date::civil(y, month, d)),
        AnchorDay::Last if month == 12 => assert!(target.add(1) == Date::civil(y + 1, 1, 1)),
        AnchorDay::Last => assert!(target.add(1) == Date::civil(y, month + 1, 1)),
    }
}

#[kani::proof]
fn anchor_targets_are_365_or_366_days_apart() {
    let (y, month, day) = (any_year(), any_month(), any_anchor_day());
    let days = anchor_target(y, month, day).days_until(anchor_target(y + 1, month, day));
    assert!(matches!(days, 365 | 366));
}

// A weekday falls once in any seven days in a row, so the weekday and the
// distance together leave one possible date: the latest on or before the
// target, the earliest on or after it, or the closest to it.
fn check_pick(rule: Rule, applied: Rule) {
    let (target, qualifying) = (any_day(), any_weekday());
    let picked = pick_weekday(target, qualifying, applied);
    assert!(picked.weekday() == qualifying);
    let distance = target.days_until(picked);
    assert!(match rule {
        Rule::Last => (-6..=0).contains(&distance),
        Rule::First => (0..=6).contains(&distance),
        Rule::Nearest => (-3..=3).contains(&distance),
    });
}

#[kani::proof]
fn pick_weekday_is_the_day_the_rule_describes() {
    let rule = any_rule();
    check_pick(rule, rule);
}

#[kani::proof]
#[kani::should_panic]
fn control_nearest_rounded_as_first() {
    check_pick(Rule::Nearest, Rule::First);
}

#[kani::proof]
fn the_day_before_week_start_ends_a_week() {
    let week_start = any_weekday();
    let last = any_day();
    kani::assume(last.weekday() == week_start.plus(-1));
    assert!(last.add(1).weekday() == week_start);
}

// With the targets 365 or 366 days apart, this gives every week-based year
// 364 or 371 days.
fn check_year_between_picks(rule: Rule, next_rule: Rule) {
    let (target, qualifying) = (any_day(), any_weekday());
    let next = target.add(if kani::any() { 365 } else { 366 });
    let days = pick_weekday(target, qualifying, rule)
        .days_until(pick_weekday(next, qualifying, next_rule));
    assert!(matches!(days, 364 | 371));
}

#[kani::proof]
fn picks_a_year_apart_are_364_or_371_days_apart() {
    let rule = any_rule();
    check_year_between_picks(rule, rule);
}

#[kani::proof]
#[kani::should_panic]
fn control_year_ends_rounded_by_different_rules() {
    check_year_between_picks(Rule::Last, Rule::First);
}

// `search_key` always finds the year that contains the date, also when it
// returns its last candidate, y + 2, without looking at it. One proof over whole rules did not
// finish in 25 minutes, so it is in three parts:
//
// 1. for any rule whose years meet and are not empty, `search_key` finds the
//    year of every date from the start of year y - 2 to the end of year
//    y + 2, where y is the date's calendar year;
// 2. every date is between 1 January and 31 December of its calendar year;
// 3. for every valid rule, those five fiscal years cover that calendar year.
//
// The proofs above show that the years meet and are not empty.

/// `hidden`, relative to `y`, is a year that `search_key` is told is empty, so
/// that it searches as if that candidate were missing.
fn check_search_key(hidden: Option<i32>) {
    let date = {
        let days: i32 = kani::any();
        kani::assume((0..=Date::MIN.days_until(Date::MAX)).contains(&days));
        Date::MIN.add(days)
    };
    let y = date.year();
    // starts[i] is the first day of year y - 2 + i.
    let mut starts = [Date::MIN; 6];
    for start in &mut starts {
        *start = any_day();
    }
    kani::assume(starts.windows(2).all(|w| w[0] < w[1]));
    kani::assume(starts[0] <= date && date < starts[5]);
    let bounds = |k: i32| {
        let i = (k - (y - 2)) as usize;
        (starts[i], starts[i + 1])
    };
    let seen = |k: i32| {
        if hidden == Some(k - y) {
            (Date::MAX, Date::MIN)
        } else {
            bounds(k)
        }
    };
    let (start, end) = bounds(search_key(seen, date));
    assert!(start <= date && date < end);
}

#[kani::proof]
fn search_key_finds_the_date_when_five_years_cover_it() {
    check_search_key(None);
}

#[kani::proof]
#[kani::should_panic]
fn control_search_key_without_y_minus_2() {
    check_search_key(Some(-2));
}

#[kani::proof]
fn every_date_is_in_its_calendar_year() {
    let days: i32 = kani::any();
    kani::assume((0..=Date::MIN.days_until(Date::MAX)).contains(&days));
    let date = Date::MIN.add(days);
    let y = date.year();
    assert!(Date::civil(y, 1, 1) <= date && date <= Date::civil(y, 12, 31));
}

#[kani::proof]
fn fixed_date_years_start_in_their_calendar_year() {
    let (month, day, short_month) = any_fixed_start();
    let y = any_year();
    let start = fixed_bounds(month, day, short_month, y).0;
    assert!(Date::civil(y, 1, 1) <= start && start <= Date::civil(y, 12, 31));
}

// A week-based year y starts at most 6 days before the target of year y - 1
// and at most 7 days after the target of year y (`pick_weekday` moves at most
// 6 days, and `edge: "end"` adds 1). So year y - 2 starts by 7 January of
// y - 1, and year y + 2 ends no earlier than 26 December of y + 1.
#[kani::proof]
fn anchor_targets_are_in_their_calendar_year() {
    let (y, month, day) = (any_year(), any_month(), any_anchor_day());
    let target = anchor_target(y, month, day);
    assert!(Date::civil(y, 1, 1) <= target && target <= Date::civil(y, 12, 31));
}

// Weeks. The proofs hold for any first day and length within the supported
// dates, not only for the lengths a rule gives, so they cover table years and
// transitions, which can have any length. `Timeline::year_in` builds each year
// with the same `start`, `end` and `week_origin` as here; the other fields play
// no part in weeks.

/// Any `[start, end)` that is not empty and lies in the supported dates.
pub(super) fn any_year_dates() -> (Date, Date) {
    let (start, end) = (any_day(), any_day());
    kani::assume(Date::MIN <= start && start < end && end <= Date::MAX);
    (start, end)
}

pub(super) fn year_with_weeks(
    (start, end): (Date, Date),
    week_start: Weekday,
) -> FiscalYear<'static> {
    FiscalYear {
        key: Key(0),
        segment: 0,
        position: 0,
        source: Source::TopLevel,
        start,
        end,
        origin: week_origin(start, week_start),
        quarter_totals: &[0],
        division: Division::Table { starts: &[] },
        special: 0,
    }
}

// Week 1 runs from the year's first day to the day before the first
// `week_start` day after it, or to the year's last day if that comes first.
fn check_week_1(week_start: Weekday, counted_from: Weekday) {
    let fy = year_with_weeks(any_year_dates(), counted_from);
    let next = fy.start.add(kani::any_where(|n| (1..=7).contains(n)));
    kani::assume(next.weekday() == week_start);
    assert!(fy.week_bounds(1) == (fy.start, next.min(fy.end)));
    assert!((fy.count(Level::Week) == 1) == (next >= fy.end));
}

#[kani::proof]
fn week_1_starts_with_the_year_and_ends_before_the_next_week_start() {
    let week_start = any_weekday();
    check_week_1(week_start, week_start);
}

#[kani::proof]
#[kani::should_panic]
fn control_weeks_counted_from_the_wrong_weekday() {
    let week_start = any_weekday();
    check_week_1(week_start, week_start.plus(1));
}

// With week 1 above, this makes the weeks tile the year. That every later week
// starts on `week_start` is by induction, because one proof of it for any week
// did not finish in 15 minutes: week 2 starts where week 1 ends, on
// `week_start`; week w + 1 starts 7 days after week w; and 7 days after a
// `week_start` day is another, as the proof after this one shows.
#[kani::proof]
fn later_weeks_follow_on_and_have_7_days_except_the_last() {
    let fy = year_with_weeks(any_year_dates(), any_weekday());
    let (w, weeks): (u32, u32) = (kani::any(), fy.count(Level::Week));
    kani::assume(2 <= w && w <= weeks);
    let (start, end) = fy.week_bounds(w);
    assert!(start == fy.week_bounds(w - 1).1);
    if w < weeks {
        assert!(start.days_until(end) == 7);
    } else {
        assert!(end == fy.end);
        assert!((1..=7).contains(&start.days_until(end)));
    }
}

#[kani::proof]
fn seven_days_later_is_the_same_weekday() {
    let day = any_day();
    assert!(day.add(7).weekday() == day.weekday());
}

/// `shift` moves the day that `week_of`, but not `week_bounds`, counts from.
fn check_week_of(shift: i32) {
    let fy = year_with_weeks(any_year_dates(), any_weekday());
    let (date, w): (Date, u32) = (any_day(), kani::any());
    kani::assume(fy.start <= date && date < fy.end);
    kani::assume(1 <= w && w <= fy.count(Level::Week));
    let mut shifted = fy;
    shifted.origin = fy.origin.add(shift);
    let found = shifted.week_of(date);
    assert!(1 <= found && found <= fy.count(Level::Week));
    let (start, end) = fy.week_bounds(w);
    assert!((start <= date && date < end) == (w == found));
}

#[kani::proof]
fn week_of_is_the_only_week_that_contains_the_date() {
    check_week_of(0);
}

#[kani::proof]
#[kani::should_panic]
fn control_week_of_counts_from_a_day_late() {
    check_week_of(1);
}
