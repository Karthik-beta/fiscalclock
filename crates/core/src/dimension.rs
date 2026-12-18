// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::Write;

use crate::calendar::{FiscalCalendar, Level, Location, MAX_LABEL_BYTES};
use crate::date::{Date, Weekday};
use crate::error::{Error, ErrorCode};
use crate::json::{write_date, write_list, write_str};
use crate::timeline::{FiscalYear, add_counts};

/// One day of the date dimension.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct DimensionRow {
    /// Where the day falls at every level.
    pub location: Location,
    /// The 1-based position of the day's period among the regular periods of
    /// its quarter.
    pub period_of_quarter: u32,
    /// 1 plus the number of week starts (days that are `week.starts_on`)
    /// after the quarter's first day, up to and including the day.
    pub week_of_quarter: u32,
    /// As `week_of_quarter`, within the day's period.
    pub week_of_period: u32,
    /// The 1-based position of the day's fiscal year among the calendar's
    /// supported fiscal years.
    pub year_seq: u32,
    /// The quarters of every earlier supported fiscal year, plus the day's
    /// quarter index.
    pub quarter_seq: u32,
    /// The regular periods of every earlier supported fiscal year, plus the
    /// day's period index. Special periods are not counted.
    pub period_seq: u32,
    /// The weeks of every earlier supported fiscal year, plus the day's week
    /// index.
    pub week_seq: u32,
    /// The number of weeks in the day's fiscal year.
    pub weeks_in_year: u32,
    /// One label per entry of [`FiscalCalendar::label_columns`], in the same
    /// order; `None` when the label cannot be formatted, such as a `{yyyy}`
    /// year number outside 1–9999.
    pub labels: Vec<Option<String>>,
}

/// The fixed columns of a dimension row, before the label columns.
pub const FIXED_COLUMNS: [&str; 32] = [
    "date",
    "calendar_id",
    "fiscal_year",
    "quarter",
    "period",
    "week",
    "day_of_year",
    "day_of_quarter",
    "day_of_period",
    "day_of_week",
    "year_start",
    "year_last_day",
    "quarter_start",
    "quarter_last_day",
    "period_start",
    "period_last_day",
    "week_start",
    "week_last_day",
    "year_has_extra_week",
    "period_has_extra_week",
    "week_is_extra_week",
    "period_of_quarter",
    "week_of_quarter",
    "week_of_period",
    "year_seq",
    "quarter_seq",
    "period_seq",
    "week_seq",
    "days_in_year",
    "days_in_quarter",
    "days_in_period",
    "weeks_in_year",
];

/// One cell of a dimension row, borrowing its text from the calendar or the row.
enum Cell<'a> {
    Text(&'a str),
    Date(Date),
    Int(i64),
    Bool(bool),
    Null,
}

impl Cell<'_> {
    fn write_csv(&self, out: &mut String) {
        match *self {
            Cell::Text(s) => csv_field(out, s),
            // The ISO form of a date has no character that CSV quotes.
            Cell::Date(d) => {
                let _ = write!(out, "{d}");
            }
            Cell::Int(n) => {
                let _ = write!(out, "{n}");
            }
            Cell::Bool(b) => out.push_str(if b { "true" } else { "false" }),
            Cell::Null => {}
        }
    }

    fn write_json(&self, out: &mut String) {
        match *self {
            Cell::Text(s) => write_str(out, s),
            Cell::Date(d) => write_date(out, d),
            Cell::Int(n) => {
                let _ = write!(out, "{n}");
            }
            Cell::Bool(b) => out.push_str(if b { "true" } else { "false" }),
            Cell::Null => out.push_str("null"),
        }
    }
}

impl FiscalCalendar {
    /// One row per day in `[start, end_exclusive)`, at most 146,097 days (400 years).
    ///
    /// # Errors
    ///
    /// `INVALID_ARGUMENT` at `end_exclusive` when `start` is after it or the
    /// range is longer than 146,097 days. `OUT_OF_RANGE` at `start`, or at
    /// `end_exclusive` for the range's last day, when that day's fiscal year is
    /// outside the supported range. An empty range returns no rows without the
    /// range check. `INVALID_ARGUMENT` at `end_exclusive` also when the names
    /// and labels of the label columns, over all days, exceed 128 MiB.
    pub fn dimension(&self, start: Date, end_exclusive: Date) -> Result<Vec<DimensionRow>, Error> {
        let days = self.dimension_span(start, end_exclusive)?;
        let mut rows = Vec::with_capacity(days as usize);
        let name_bytes: usize = self.label_columns().iter().map(String::len).sum();
        let mut label_bytes = 0;
        // The previous row's fiscal year and the counts before it. Days are
        // consecutive, so a new fiscal year follows the previous one.
        let mut previous: Option<(FiscalYear<'_>, [u32; 4])> = None;
        for d in 0..days {
            let (fy, location) = self.locate_in(start.add(d), "start")?;
            let base = match previous {
                Some((prev, base)) if prev.key == fy.key => base,
                Some((prev, base)) => add_counts(base, &prev),
                None => self.timeline.counts_before(fy.key),
            };
            previous = Some((fy, base));
            let labels: Vec<Option<String>> = self
                .label_slots()
                .map(|(s, l)| self.label_for(s, l, &location, &fy))
                .collect();
            label_bytes += name_bytes + labels.iter().flatten().map(String::len).sum::<usize>();
            if label_bytes > MAX_LABEL_BYTES {
                return Err(Error::new(
                    ErrorCode::InvalidArgument,
                    "end_exclusive",
                    "the label columns of this range have more than 128 MiB of text",
                )
                .hint("split the range into shorter ones, or use fewer schemes"));
            }
            rows.push(self.row(&fy, location, base, labels));
        }
        Ok(rows)
    }

    fn row(
        &self,
        fy: &FiscalYear<'_>,
        location: Location,
        base: [u32; 4],
        labels: Vec<Option<String>>,
    ) -> DimensionRow {
        let l = &location;
        let index = |p: &crate::calendar::Period| p.index.unwrap_or(0);
        let starts_on = self.def.week_start;
        DimensionRow {
            period_of_quarter: index(&l.period) + 1 - fy.quarter_periods(index(&l.quarter)).0,
            week_of_quarter: 1 + week_starts_after(l.quarter.start, l.date, starts_on),
            week_of_period: 1 + week_starts_after(l.period.start, l.date, starts_on),
            year_seq: base[0] + 1,
            quarter_seq: base[1] + index(&l.quarter),
            period_seq: base[2] + index(&l.period),
            week_seq: base[3] + index(&l.week),
            weeks_in_year: fy.count(Level::Week),
            location,
            labels,
        }
    }

    /// The same rows as [`FiscalCalendar::dimension`], as RFC 4180 CSV with a
    /// header row, `\n` line endings and a final newline.
    ///
    /// # Errors
    ///
    /// The same as [`FiscalCalendar::dimension`].
    pub fn dimension_csv(&self, start: Date, end_exclusive: Date) -> Result<String, Error> {
        let rows = self.dimension(start, end_exclusive)?;
        let mut out = String::new();
        write_list(&mut out, self.columns(), |out, name| csv_field(out, &name));
        out.push('\n');
        for row in &rows {
            write_list(&mut out, self.cells(row), |out, cell| cell.write_csv(out));
            out.push('\n');
        }
        Ok(out)
    }

    /// The fixed columns followed by the label columns.
    fn columns(&self) -> Vec<String> {
        FIXED_COLUMNS
            .iter()
            .map(|c| String::from(*c))
            .chain(self.label_columns())
            .collect()
    }

    fn cells<'a>(&'a self, row: &'a DimensionRow) -> Vec<Cell<'a>> {
        let l = &row.location;
        let index = |i: Option<u32>| i.map_or(Cell::Null, |i| Cell::Int(i64::from(i)));
        let mut cells = Vec::with_capacity(FIXED_COLUMNS.len() + row.labels.len());
        cells.extend([
            Cell::Date(l.date),
            Cell::Text(self.calendar_id()),
            Cell::Int(i64::from(l.year.year)),
            index(l.quarter.index),
            index(l.period.index),
            index(l.week.index),
            Cell::Int(i64::from(l.day_of_year)),
            Cell::Int(i64::from(l.day_of_quarter)),
            Cell::Int(i64::from(l.day_of_period)),
            Cell::Int(i64::from(l.day_of_week)),
            Cell::Date(l.year.start),
            Cell::Date(l.year.last_day()),
            Cell::Date(l.quarter.start),
            Cell::Date(l.quarter.last_day()),
            Cell::Date(l.period.start),
            Cell::Date(l.period.last_day()),
            Cell::Date(l.week.start),
            Cell::Date(l.week.last_day()),
            Cell::Bool(l.year.has_extra_week),
            Cell::Bool(l.period.has_extra_week),
            Cell::Bool(l.week.has_extra_week),
            Cell::Int(i64::from(row.period_of_quarter)),
            Cell::Int(i64::from(row.week_of_quarter)),
            Cell::Int(i64::from(row.week_of_period)),
            Cell::Int(i64::from(row.year_seq)),
            Cell::Int(i64::from(row.quarter_seq)),
            Cell::Int(i64::from(row.period_seq)),
            Cell::Int(i64::from(row.week_seq)),
            Cell::Int(i64::from(l.year.days)),
            Cell::Int(i64::from(l.quarter.days)),
            Cell::Int(i64::from(l.period.days)),
            Cell::Int(i64::from(row.weeks_in_year)),
        ]);
        cells.extend(
            row.labels
                .iter()
                .map(|s| s.as_deref().map_or(Cell::Null, Cell::Text)),
        );
        cells
    }

    pub(crate) fn write_rows_json(&self, out: &mut String, rows: &[DimensionRow]) {
        let names = self.columns();
        out.push('[');
        write_list(out, rows, |out, row| {
            out.push('{');
            write_list(
                out,
                names.iter().zip(self.cells(row)),
                |out, (name, cell)| {
                    write_str(out, name);
                    out.push(':');
                    cell.write_json(out);
                },
            );
            out.push('}');
        });
        out.push(']');
    }
}

/// The number of days in `(after, to]` that fall on `starts_on`.
fn week_starts_after(after: Date, to: Date, starts_on: Weekday) -> u32 {
    let span = after.days_until(to);
    let first = match (starts_on.index() + 7 - after.weekday().index()) % 7 {
        0 => 7,
        n => n as i32,
    };
    if span < first {
        0
    } else {
        ((span - first) / 7 + 1) as u32
    }
}

fn csv_field(out: &mut String, s: &str) {
    if s.contains([',', '"', '\n', '\r']) {
        out.push('"');
        out.push_str(&s.replace('"', "\"\""));
        out.push('"');
    } else {
        out.push_str(s);
    }
}
