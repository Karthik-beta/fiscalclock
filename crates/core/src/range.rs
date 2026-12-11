// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Range operations: `overlapping`, `to_date` and `trailing` (ADR-0043).

use alloc::format;
use alloc::vec::Vec;

use crate::calendar::{FiscalCalendar, Level, Location, Period, out_of_range};
use crate::date::Date;
use crate::error::{Error, ErrorCode};
use crate::timeline::{FiscalYear, Key};

/// The most periods `trailing` returns.
pub const MAX_TRAILING: u32 = 10_000;

/// The period containing a date and its part up to that date, returned by
/// [`FiscalCalendar::to_date`].
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct ToDate {
    /// The period containing the date.
    pub period: Period,
    /// The period's first day.
    pub start: Date,
    /// The day after the date.
    pub end_exclusive: Date,
    /// The number of days from `start` up to and including the date.
    pub days: u32,
}

fn at(location: &Location, level: Level) -> Period {
    match level {
        Level::Year => location.year,
        Level::Quarter => location.quarter,
        Level::Period => location.period,
        Level::Week => location.week,
    }
}

/// A position in the sequence of regular periods at one level: a fiscal year
/// and a 1-based index within it (1 for a year).
type Position<'a> = (FiscalYear<'a>, u32);

impl FiscalCalendar {
    /// The located period at `level`, and its position.
    fn position(&self, date: Date, level: Level) -> Result<(Period, Position<'_>), Error> {
        let (fy, location) = self.locate_in(date, "date")?;
        let p = at(&location, level);
        Ok((p, (fy, p.index.unwrap_or(1))))
    }

    /// The period one step after (`forward`) or before a position, as
    /// `shift(p, ±1)` gives it, without its range checks: special periods are
    /// past `count`, so they are skipped. `None` outside the supported range.
    fn step<'a>(
        &'a self,
        level: Level,
        (fy, i): Position<'a>,
        forward: bool,
    ) -> Option<Position<'a>> {
        if forward && i < fy.count(level) {
            Some((fy, i + 1))
        } else if !forward && i > 1 {
            Some((fy, i - 1))
        } else {
            let key = if forward { fy.key.0 + 1 } else { fy.key.0 - 1 };
            let next = self.timeline.year(Key(key))?;
            Some((next, if forward { 1 } else { next.count(level) }))
        }
    }

    fn period_at(&self, level: Level, (fy, i): Position<'_>) -> Period {
        self.make(level, &fy, (level != Level::Year).then_some(i))
    }

    /// The periods at `level` that share at least one day with
    /// `[start, end_exclusive)`, in order. Special periods hold no days, so
    /// they are never included. An empty range gives no periods.
    ///
    /// # Errors
    ///
    /// `INVALID_ARGUMENT` at `end_exclusive` when it is before `start` or the
    /// range has more than 146,097 days. `OUT_OF_RANGE` at `start` or
    /// `end_exclusive` when the fiscal year of the range's first or last day
    /// is outside the supported range.
    pub fn overlapping(
        &self,
        level: Level,
        start: Date,
        end_exclusive: Date,
    ) -> Result<Vec<Period>, Error> {
        if self.dimension_span(start, end_exclusive)? == 0 {
            return Ok(Vec::new());
        }
        let (fy, location) = self.locate_in(start, "start")?;
        let mut p = at(&location, level);
        let mut pos = (fy, p.index.unwrap_or(1));
        let mut out = Vec::new();
        loop {
            let end = p.end_exclusive;
            out.push(p);
            if end >= end_exclusive {
                return Ok(out);
            }
            // The range's last day is in a supported fiscal year, so the next
            // period exists.
            pos = self
                .step(level, pos, true)
                .ok_or_else(|| out_of_range("end_exclusive", "the next period".into()))?;
            p = self.period_at(level, pos);
        }
    }

    /// The period at `level` containing `date`, and its part from its first
    /// day up to and including `date`.
    ///
    /// # Errors
    ///
    /// `OUT_OF_RANGE` at `date` when its fiscal year is outside the supported
    /// range.
    pub fn to_date(&self, level: Level, date: Date) -> Result<ToDate, Error> {
        let period = at(&self.locate_at(date, "date")?, level);
        Ok(ToDate {
            period,
            start: period.start,
            end_exclusive: date.add(1),
            days: period.start.days_until(date) as u32 + 1,
        })
    }

    /// The `n` periods at `level` that end with the one containing `date`,
    /// oldest first. Each is the [`shift`](Self::shift) by 1 of the one
    /// before, so special periods are skipped.
    ///
    /// # Errors
    ///
    /// `INVALID_ARGUMENT` at `n` when `n` is not 1 to 10,000. `OUT_OF_RANGE`
    /// at `date` when its fiscal year is outside the supported range, and at
    /// `n` when the first period would be before the first supported fiscal
    /// year.
    pub fn trailing(&self, level: Level, date: Date, n: u32) -> Result<Vec<Period>, Error> {
        if !(1..=MAX_TRAILING).contains(&n) {
            return Err(Error::new(
                ErrorCode::InvalidArgument,
                "n",
                "n must be 1 to 10,000",
            ));
        }
        let (last, mut pos) = self.position(date, level)?;
        let mut out = Vec::with_capacity(n as usize);
        out.push(last);
        for _ in 1..n {
            pos = self
                .step(level, pos, false)
                .ok_or_else(|| out_of_range("n", format!("the {n} periods up to {date}")))?;
            out.push(self.period_at(level, pos));
        }
        out.reverse();
        Ok(out)
    }
}
