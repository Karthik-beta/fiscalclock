// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The bulk path of `FiscalCalendar.locate_arrow` (ADR-0057): a column of days
//! as bytes in, the bytes of each result column out. `_arrow.py` converts them
//! from and to the columns of Polars and pyarrow.
//!
//! It only converts. Every value in the result is a field of the
//! `fiscalclock::Location` that the core returns for that date.

use fiscalclock::{Date, Error, ErrorCode, FiscalCalendar, Location, json};

type Value = fn(&Location) -> Option<i32>;

/// Name, type and value of each column. A name that `dimension` also has means
/// the same there. The values of every type are i32: a date counts days from
/// 1970-01-01, and a bool is 0 or 1.
pub static COLUMNS: [(&str, &str, Value); 33] = [
    ("date", "date", |l| day(l.date)),
    ("fiscal_year", "int", |l| Some(l.year.year)),
    ("quarter", "int", |l| int(l.quarter.index)),
    ("period", "int", |l| int(l.period.index)),
    ("week", "int", |l| int(l.week.index)),
    ("day_of_year", "int", |l| int(Some(l.day_of_year))),
    ("day_of_quarter", "int", |l| int(Some(l.day_of_quarter))),
    ("day_of_period", "int", |l| int(Some(l.day_of_period))),
    ("day_of_week", "int", |l| int(Some(l.day_of_week))),
    ("year_start", "date", |l| day(l.year.start)),
    ("year_end_exclusive", "date", |l| day(l.year.end_exclusive)),
    ("year_last_day", "date", |l| day(l.year.last_day())),
    ("quarter_start", "date", |l| day(l.quarter.start)),
    ("quarter_end_exclusive", "date", |l| {
        day(l.quarter.end_exclusive)
    }),
    ("quarter_last_day", "date", |l| day(l.quarter.last_day())),
    ("period_start", "date", |l| day(l.period.start)),
    ("period_end_exclusive", "date", |l| {
        day(l.period.end_exclusive)
    }),
    ("period_last_day", "date", |l| day(l.period.last_day())),
    ("week_start", "date", |l| day(l.week.start)),
    ("week_end_exclusive", "date", |l| day(l.week.end_exclusive)),
    ("week_last_day", "date", |l| day(l.week.last_day())),
    ("year_has_extra_week", "bool", |l| {
        flag(l.year.has_extra_week)
    }),
    ("quarter_has_extra_week", "bool", |l| {
        flag(l.quarter.has_extra_week)
    }),
    ("period_has_extra_week", "bool", |l| {
        flag(l.period.has_extra_week)
    }),
    ("week_is_extra_week", "bool", |l| {
        flag(l.week.has_extra_week)
    }),
    ("days_in_year", "int", |l| int(Some(l.year.days))),
    ("days_in_quarter", "int", |l| int(Some(l.quarter.days))),
    ("days_in_period", "int", |l| int(Some(l.period.days))),
    ("days_in_week", "int", |l| int(Some(l.week.days))),
    ("year_weeks", "int", |l| int(l.year.weeks)),
    ("quarter_weeks", "int", |l| int(l.quarter.weeks)),
    ("period_weeks", "int", |l| int(l.period.weeks)),
    ("week_weeks", "int", |l| int(l.week.weeks)),
];

/// Days from 0001-01-01, `Date::MIN`, to 1970-01-01.
const UNIX_EPOCH: i32 = 719_162;

fn day(date: Date) -> Option<i32> {
    Some(Date::MIN.days_until(date) - UNIX_EPOCH)
}

fn int(value: Option<u32>) -> Option<i32> {
    // Every count is at most the number of days in the years 1 to 9999.
    value.map(|v| v as i32)
}

fn flag(value: bool) -> Option<i32> {
    Some(i32::from(value))
}

/// Locates each of `days`, native-endian i64 values that count from 1970-01-01,
/// where `i64::MIN` is a null. Returns the native-endian i32 values of each of
/// [`COLUMNS`], where `i32::MIN` is a null, or the errors JSON. An error counts
/// its row from `first_row`.
pub fn locate_days(
    cal: &FiscalCalendar,
    days: &[u8],
    first_row: usize,
) -> Result<Vec<Vec<u8>>, String> {
    let mut columns: Vec<Vec<u8>> = COLUMNS
        .iter()
        .map(|_| Vec::with_capacity(days.len() / 2))
        .collect();
    let days = days
        .chunks_exact(8)
        .filter_map(|day| <[u8; 8]>::try_from(day).ok());
    for (row, day) in days.map(i64::from_ne_bytes).enumerate() {
        let location = if day == i64::MIN {
            None
        } else {
            Some(locate_day(cal, day, first_row + row)?)
        };
        for (column, (_, _, value)) in columns.iter_mut().zip(&COLUMNS) {
            let value = location.as_ref().and_then(value).unwrap_or(i32::MIN);
            column.extend_from_slice(&value.to_ne_bytes());
        }
    }
    Ok(columns)
}

/// Locates the day `days` after 1970-01-01, which is in row `row`.
fn locate_day(cal: &FiscalCalendar, days: i64, row: usize) -> Result<Location, String> {
    let error = match Date::MIN.checked_add_days(days.saturating_add(i64::from(UNIX_EPOCH))) {
        Some(date) => match cal.locate(date) {
            Ok(location) => return Ok(location),
            Err(error) => Error {
                path: format!("dates[{row}]"),
                ..error
            },
        },
        None => Error {
            code: ErrorCode::OutOfRange,
            path: format!("dates[{row}]"),
            message: format!("{days} days from 1970-01-01 is outside the years 0001-9999"),
            hint: None,
            details: None,
        },
    };
    Err(json::errors_json(&[error]))
}
