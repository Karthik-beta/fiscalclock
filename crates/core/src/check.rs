// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `check`: a dataset's period against the calendar (ADR-0056, proposed).

use alloc::vec::Vec;

use crate::calendar::{FiscalCalendar, Level, Period};
use crate::date::Date;
use crate::error::{Candidate, Details, Error, ErrorCode};

/// The most rows one `check` call of the JSON API takes.
pub(crate) const MAX_ROWS: usize = 10_000;

/// The most candidates one `check` call of the JSON API returns, over all
/// rows. A label can have 128 or more, so the rows alone do not bound the
/// output.
pub(crate) const MAX_CANDIDATES: usize = 100_000;

/// What the `end` of a [`CheckRow`] means. There is no default.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Ends {
    /// `end` is the period's last day.
    Inclusive,
    /// `end` is the day after the period's last day.
    Exclusive,
}

/// How a [`CheckRow`] names its period.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum PeriodName<'a> {
    /// A label, read as [`FiscalCalendar::parse`] reads it.
    Label(&'a str),
    /// Coordinates, read as [`FiscalCalendar::period`] reads them.
    Coordinates {
        /// The level.
        level: Level,
        /// The fiscal year number under the default naming scheme.
        year: i32,
        /// 1-based position within the fiscal year; `None` for a year.
        index: Option<u32>,
    },
}

/// One row of a dataset: a named period and the bounds the dataset gives it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct CheckRow<'a> {
    /// The period's name.
    pub name: PeriodName<'a>,
    /// Its first day in the dataset.
    pub start: Date,
    /// Its end in the dataset, which [`Ends`] says how to read.
    pub end: Date,
}

/// The result of [`FiscalCalendar::check`] for one row.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Checked {
    /// The row's start and end are the period's.
    Match(Period),
    /// The start, the end or both differ from those of this period.
    Mismatch(Period),
    /// The name denotes no period: `LABEL_NOT_RECOGNISED`, `OUT_OF_RANGE` or
    /// `PERIOD_NOT_FOUND`.
    Unknown(ErrorCode),
    /// The label denotes more than one period. The row's dates are not used to
    /// pick one.
    Ambiguous(Vec<Candidate>),
}

impl FiscalCalendar {
    /// Compares a dataset's row with the period it names.
    ///
    /// ```
    /// use fiscalclock::{CheckRow, Checked, Ends, FiscalCalendar, PeriodName};
    ///
    /// let april = FiscalCalendar::from_json(r#"{"spec_version": 1,
    ///   "year": {"type": "fixed_date", "start": {"month": 4, "day": 1}},
    ///   "week": {"starts_on": "monday", "numbering": "contains_start"},
    ///   "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3,3,3,3]},
    ///   "naming": {"default": "fy", "schemes": {"fy": {"year_number": "start",
    ///              "templates": {"year": "FY{yyyy}"}}}}}"#).unwrap();
    /// let row = CheckRow {
    ///     name: PeriodName::Label("FY2025"),
    ///     start: "2025-04-01".parse().unwrap(),
    ///     end: "2026-03-31".parse().unwrap(),
    /// };
    /// assert!(matches!(april.check(&row, Ends::Inclusive), Ok(Checked::Match(_))));
    /// assert!(matches!(april.check(&row, Ends::Exclusive), Ok(Checked::Mismatch(_))));
    /// ```
    ///
    /// # Errors
    ///
    /// `INVALID_ARGUMENT` at `index` when a year is given an index or any other
    /// level none. A name that denotes no period is a result, not an error.
    pub fn check(&self, row: &CheckRow<'_>, ends: Ends) -> Result<Checked, Error> {
        let named = match row.name {
            PeriodName::Label(label) => self.parse(label),
            PeriodName::Coordinates { level, year, index } => self.period(level, year, index),
        };
        let period = match named {
            Ok(period) => period,
            Err(Error {
                details: Some(Details::Candidates(candidates)),
                ..
            }) => return Ok(Checked::Ambiguous(candidates)),
            Err(e) if e.code == ErrorCode::InvalidArgument => return Err(e),
            Err(e) => return Ok(Checked::Unknown(e.code)),
        };
        let end = match ends {
            Ends::Inclusive => period.last_day(),
            Ends::Exclusive => period.end_exclusive,
        };
        Ok(if (row.start, row.end) == (period.start, end) {
            Checked::Match(period)
        } else {
            Checked::Mismatch(period)
        })
    }
}
