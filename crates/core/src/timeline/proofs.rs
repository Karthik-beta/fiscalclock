// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of the year boundaries in `timeline.rs` (ADR-0054). Run by
//! `.github/workflows/kani.yml`. The properties are those of
//! `spec/definition-v1.md`, for every rule that validation accepts.

use super::*;

/// Any rule key whose boundaries the core computes: the supported years, and
/// the few on either side that `Timeline::new` and `search_key` look at.
fn any_year() -> i32 {
    let y: i32 = kani::any();
    kani::assume((-4..=10_004).contains(&y));
    y
}

fn any_month() -> u32 {
    let month: u32 = kani::any();
    kani::assume((1..=12).contains(&month));
    month
}

fn any_weekday() -> Weekday {
    let i: u32 = kani::any();
    kani::assume(i < 7);
    Weekday::from_index(i)
}

/// `start.month`, `start.day` and `short_month` of any valid `fixed_date`
/// year: `short_month` is present exactly when the day is 29 or later.
fn any_fixed_start() -> (u32, u32, Option<ShortMonth>) {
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

/// Any valid `anchor` of a `week_based` year.
fn any_anchor() -> (Edge, u32, AnchorDay, Rule) {
    let edge = if kani::any() { Edge::End } else { Edge::Start };
    let day = if kani::any() {
        AnchorDay::Last
    } else {
        let d: u32 = kani::any();
        kani::assume((1..=28).contains(&d));
        AnchorDay::Day(d)
    };
    let rule = match kani::any::<u8>() {
        0 => Rule::Last,
        1 => Rule::First,
        _ => Rule::Nearest,
    };
    (edge, any_month(), day, rule)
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

// A weekday falls once in any seven days in a row, so the weekday and the
// distance together leave one possible date: the latest on or before the
// target, the earliest on or after it, or the closest to it.
#[kani::proof]
fn week_boundary_is_the_day_the_rule_describes() {
    let anchor = any_anchor();
    let (edge, month, day, rule) = anchor;
    let (week_start, y) = (any_weekday(), any_year());
    let boundary = week_boundary(anchor, week_start, y);

    let days_after = match edge {
        Edge::End => 1,
        Edge::Start => 0,
    };
    assert!((boundary.weekday().index() + days_after) % 7 == week_start.index());

    let target = match day {
        AnchorDay::Day(d) => Date::civil(y, month, d),
        AnchorDay::Last if month == 12 => Date::civil(y + 1, 1, 1).add(-1),
        AnchorDay::Last => Date::civil(y, month + 1, 1).add(-1),
    };
    let distance = target.days_until(boundary);
    assert!(match rule {
        Rule::Last => (-6..=0).contains(&distance),
        Rule::First => (0..=6).contains(&distance),
        Rule::Nearest => (-3..=3).contains(&distance),
    });
}

#[kani::proof]
fn fixed_date_years_meet_and_have_365_or_366_days() {
    let (month, day, short_month) = any_fixed_start();
    let y = any_year();
    let (start, end) = fixed_bounds(month, day, short_month, y);
    assert!(matches!(start.days_until(end), 365 | 366));
    assert!(end == fixed_bounds(month, day, short_month, y + 1).0);
}

#[kani::proof]
fn week_based_years_meet_and_have_364_or_371_days() {
    let (anchor, week_start, y) = (any_anchor(), any_weekday(), any_year());
    let (start, end) = week_bounds(anchor, week_start, y);
    assert!(start.weekday() == week_start);
    assert!(matches!(start.days_until(end), 364 | 371));
    assert!(end == week_bounds(anchor, week_start, y + 1).0);
}

/// Any date a caller can pass: 0001-01-01 to 9999-12-31.
fn any_date() -> Date {
    let days: i64 = kani::any();
    kani::assume(0 <= days && days <= i64::from(Date::MIN.days_until(Date::MAX)));
    Date::MIN.add(days as i32)
}

fn contains((start, end): (Date, Date), date: Date) -> bool {
    start <= date && date < end
}

// `search_key` returns a key whose year contains the date, so it never falls
// back to a year that does not. The years meet, so that key is the only one.
#[kani::proof]
fn search_key_finds_the_fixed_date_year() {
    let (month, day, short_month) = any_fixed_start();
    let date = any_date();
    let bounds = |k| fixed_bounds(month, day, short_month, k);
    assert!(contains(bounds(search_key(bounds, date)), date));
}

fn search_key_finds_the_week_based_year(edge: Edge) {
    let anchor = any_anchor();
    kani::assume(anchor.0 == edge);
    let (week_start, date) = (any_weekday(), any_date());
    let bounds = |k| week_bounds(anchor, week_start, k);
    assert!(contains(bounds(search_key(bounds, date)), date));
}

#[kani::proof]
fn search_key_finds_the_week_based_year_anchored_at_its_end() {
    search_key_finds_the_week_based_year(Edge::End);
}

#[kani::proof]
fn search_key_finds_the_week_based_year_anchored_at_its_start() {
    search_key_finds_the_week_based_year(Edge::Start);
}
