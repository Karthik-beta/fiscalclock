// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The definitions that fit known year and quarter ends (ADR-0047).
//!
//! A year end fixes the start day of a fixed-date year and the weekday of a
//! week-based one, so at most 25 year rules are tried, and at most 57
//! definitions returned, whatever the input.

use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::Write;

use crate::calendar::Level;
use crate::date::{Date, Weekday};
use crate::definition::{
    AnchorDay, Definition, Edge, FixedDate, Rule, Scheme, Structure, WeekBased, YearNumber,
};
use crate::error::{Error, ErrorCode};
use crate::json::{write_date, write_list, write_str};
use crate::label::Template;
use crate::timeline::{FiscalYear, Key, Timeline};

/// The most dates in each list.
pub(crate) const MAX_DATES: usize = 400;

/// The week patterns tried: weeks per period, and periods per quarter.
const PATTERNS: [(&[u32], [u32; 4]); 7] = [
    (&[4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5], [3, 3, 3, 3]),
    (&[4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], [3, 3, 3, 3]),
    (&[5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4], [3, 3, 3, 3]),
    (&[4; 13], [3, 3, 3, 4]),
    (&[4; 13], [4, 3, 3, 3]),
    (&[4; 13], [3, 4, 3, 3]),
    (&[4; 13], [3, 3, 4, 3]),
];

/// The quarters tried for the extra week, in order.
const EXTRA_QUARTERS: [usize; 4] = [4, 1, 2, 3];

struct Candidate {
    def: Definition,
    timeline: Timeline,
}

impl Candidate {
    fn new(week_start: Weekday, structure: Structure) -> Candidate {
        // Every rule tried can be numbered by the year of its last day, except
        // one that ends near 31 December, which can end in either year.
        let year_number = match &structure {
            Structure::WeekBased(w) if w.month == 12 => YearNumber::Majority,
            _ => YearNumber::End,
        };
        let def = Definition {
            structure,
            history: Vec::new(),
            week_start,
            schemes: alloc::vec![Scheme {
                name: String::from("fy"),
                year_number,
                offset: 0,
                century_pivot: None,
                eras: None,
                templates: [
                    Template::compile("FY{yyyy}", Level::Year, false).ok(),
                    None,
                    None,
                    None,
                ],
                numbers: Vec::new(),
            }],
            default_scheme: 0,
        };
        Candidate {
            timeline: Timeline::new(&def),
            def,
        }
    }

    /// The highest level that has a period ending on `date`, if any.
    fn end_level(&self, date: Date) -> Option<Level> {
        let fy = self.timeline.year_at(date)?;
        let k = fy.period_of(date);
        (fy.period_bounds(k).1 == date.add(1)).then(|| closing_level(&fy, k))
    }

    fn fits(&self, year_ends: &[Date], quarter_ends: &[Date]) -> bool {
        year_ends
            .iter()
            .all(|&d| self.end_level(d) == Some(Level::Year))
            && quarter_ends
                .iter()
                .all(|&d| matches!(self.end_level(d), Some(Level::Year | Level::Quarter)))
    }

    /// The last day of every period from `from` on, with the highest level
    /// that ends on it.
    fn ends(&self, from: Date) -> impl Iterator<Item = (Date, Level)> + '_ {
        let first = self.timeline.year_at(from).map_or(0, |fy| fy.key.0);
        (first..)
            .map_while(|k| self.timeline.year(Key(k)))
            .flat_map(|fy| {
                (1..=fy.count(Level::Period))
                    .map(move |k| (fy.period_bounds(k).1.add(-1), closing_level(&fy, k)))
            })
            .filter(move |&(date, _)| date >= from)
    }
}

/// The highest level that ends with period `k` of `fy`.
fn closing_level(fy: &FiscalYear<'_>, k: u32) -> Level {
    if k == fy.count(Level::Period) {
        Level::Year
    } else if fy.quarter_periods(fy.quarter_of_period(k)).1 == k {
        Level::Quarter
    } else {
        Level::Period
    }
}

fn week_based(rule: Rule, month: u32, pattern: usize, extra_quarter: usize) -> Structure {
    let (periods, quarters) = PATTERNS[pattern];
    Structure::WeekBased(WeekBased {
        edge: Edge::End,
        month,
        day: AnchorDay::Last,
        rule,
        periods: periods.to_vec(),
        quarters: quarters.to_vec(),
        extra_period: quarters[..extra_quarter].iter().sum(),
        special_periods: 0,
    })
}

/// The first day from `from` on that ends a period of one candidate and not of
/// the other, or of a lower level there: the day, the level, and whether the
/// period is `other`'s.
fn divergence(
    first: &Candidate,
    other: &Candidate,
    from: Date,
    years_only: bool,
) -> Option<(Date, Level, bool)> {
    let compared = |e: &(Date, Level)| !years_only || e.1 == Level::Year;
    first
        .ends(from)
        .filter(compared)
        .zip(other.ends(from).filter(compared))
        .find(|(a, b)| a != b)
        // Levels are ordered from the year down, so on one day the higher level is less.
        .map(|(a, b)| {
            if a < b {
                (a.0, a.1, false)
            } else {
                (b.0, b.1, true)
            }
        })
}

/// The result JSON of `infer`.
pub(crate) fn infer(year_ends: &[Date], quarter_ends: &[Date]) -> Result<String, Error> {
    let (Some(&known), Some(from)) = (
        year_ends.first(),
        year_ends.iter().chain(quarter_ends).min().copied(),
    ) else {
        return Err(Error::new(
            ErrorCode::InvalidArgument,
            "year_ends",
            "year_ends must hold the last day of at least one fiscal year",
        )
        .hint("quarter ends alone do not show which quarter ends the year"));
    };
    let years_only = quarter_ends.is_empty();
    let (_, month, day) = known.add(1).ymd();
    let fixed = (day <= 28).then(|| {
        Candidate::new(
            Weekday::Monday,
            Structure::FixedDate(FixedDate {
                month,
                day,
                short_month: None,
                quarters: alloc::vec![3; 4],
                special_periods: 0,
            }),
        )
    });
    let week_start = known.weekday().plus(1);
    let mut candidates = Vec::new();
    for rule in [Rule::Last, Rule::Nearest] {
        for month in 1..=12 {
            if !Candidate::new(week_start, week_based(rule, month, 0, 4)).fits(year_ends, &[]) {
                continue;
            }
            // Year ends say nothing about the subdivision, so without quarter
            // ends one placeholder stands for all of them.
            let patterns = if years_only { 1 } else { PATTERNS.len() };
            let extras = if years_only { 1 } else { EXTRA_QUARTERS.len() };
            for pattern in 0..patterns {
                for &extra in &EXTRA_QUARTERS[..extras] {
                    candidates.push(Candidate::new(
                        week_start,
                        week_based(rule, month, pattern, extra),
                    ));
                }
            }
        }
    }
    // The order is a convention (spec/api-v1.md): a year from the 1st of a
    // month explains month-end dates without coincidence, so it comes first.
    if let Some(c) = fixed {
        let at = if day == 1 { 0 } else { candidates.len() };
        candidates.insert(at, c);
    }
    candidates.retain(|c| c.fits(year_ends, quarter_ends));

    let mut out = String::from("{\"candidates\":[");
    write_list(&mut out, candidates.iter().enumerate(), |out, (i, c)| {
        out.push_str("{\"definition\":");
        out.push_str(&c.def.canonical_json());
        let is_fixed = matches!(c.def.structure, Structure::FixedDate(_));
        let undetermined: &[&str] = match (is_fixed, years_only) {
            (true, true) => &["naming", "subdivision", "week.starts_on"],
            (true, false) => &["naming", "week.starts_on"],
            (false, true) => &["naming", "subdivision"],
            (false, false) => &["naming", "subdivision.extra_week.period"],
        };
        out.push_str(",\"undetermined\":[");
        write_list(out, undetermined, |out, path| write_str(out, path));
        out.push_str("],\"diverges\":");
        // The first candidate would be compared with itself to the year 9999.
        let diverges = (i > 0)
            .then(|| divergence(&candidates[0], c, from, years_only))
            .flatten();
        match diverges {
            None => out.push_str("null"),
            Some((date, level, here)) => {
                out.push_str("{\"date\":");
                write_date(out, date);
                out.push_str(",\"level\":");
                write_str(out, level.name());
                let _ = write!(out, ",\"this_candidate\":{here}}}");
            }
        }
        out.push('}');
    });
    out.push_str("]}");
    Ok(out)
}
