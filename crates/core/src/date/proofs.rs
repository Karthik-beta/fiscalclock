// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Kani proofs of `date.rs` over every supported date (ADR-0040, Gate F). Run
//! by `.github/workflows/kani.yml`. The expected values are the rules of the
//! Gregorian calendar, written out here, not results of the code under proof.

use super::*;

/// Any supported date, as its day number.
fn any_date() -> Date {
    let n: i32 = kani::any();
    kani::assume(Date::MIN.0 <= n && n <= Date::MAX.0);
    Date(n)
}

/// The month lengths, spelled out apart from `days_in_month`.
fn month_length(year: i32, month: u32) -> u32 {
    let leap = year % 400 == 0 || (year % 4 == 0 && year % 100 != 0);
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        _ if leap => 29,
        _ => 28,
    }
}

fn is_supported(year: i32, month: u32, day: u32) -> bool {
    (1..=9999).contains(&year)
        && (1..=12).contains(&month)
        && day >= 1
        && day <= month_length(year, month)
}

#[kani::proof]
fn from_ymd_accepts_exactly_the_supported_dates_and_ymd_returns_them() {
    let (y, m, d): (i32, u32, u32) = (kani::any(), kani::any(), kani::any());
    match Date::from_ymd(y, m, d) {
        Some(date) => {
            assert!(is_supported(y, m, d));
            assert!(Date::MIN <= date && date <= Date::MAX);
            assert!(date.ymd() == (y, m, d));
        }
        None => assert!(!is_supported(y, m, d)),
    }
}

#[kani::proof]
fn every_day_number_is_one_supported_date() {
    let date = any_date();
    let (y, m, d) = date.ymd();
    assert!(is_supported(y, m, d));
    assert!(days_from_civil(y, m, d) == date.0);
}

// With the two anchors below, this fixes the date of every day number.
#[kani::proof]
fn the_next_day_number_is_the_next_calendar_date() {
    let date = any_date();
    kani::assume(date < Date::MAX);
    let (y, m, d) = date.ymd();
    let next = if d < month_length(y, m) {
        (y, m, d + 1)
    } else if m < 12 {
        (y, m + 1, 1)
    } else {
        (y + 1, 1, 1)
    };
    assert!(date.add(1).ymd() == next);
}

#[kani::proof]
fn the_range_runs_from_0001_01_01_to_9999_12_31() {
    assert!(Date::MIN.ymd() == (1, 1, 1));
    assert!(Date::MAX.ymd() == (9999, 12, 31));
}

#[kani::proof]
fn checked_add_days_is_exact_and_returns_none_exactly_outside_the_range() {
    let date = any_date();
    let days: i64 = kani::any();
    // i128 cannot overflow here, so this is the true sum.
    let sum = i128::from(date.0) + i128::from(days);
    match date.checked_add_days(days) {
        Some(later) => {
            assert!(i128::from(later.0) == sum);
            assert!(Date::MIN <= later && later <= Date::MAX);
        }
        None => assert!(sum < i128::from(Date::MIN.0) || sum > i128::from(Date::MAX.0)),
    }
}

// 1970-01-01, day 0, was a Thursday, and each day is one weekday after the last.
#[kani::proof]
fn weekday_advances_by_one_each_day() {
    assert!(Date(0).weekday() == Weekday::Thursday);
    assert!(Date(0).ymd() == (1970, 1, 1));
    let date = any_date();
    kani::assume(date < Date::MAX);
    let today = date.weekday().index();
    assert!(date.add(1).weekday().index() == (today + 1) % 7);
}
