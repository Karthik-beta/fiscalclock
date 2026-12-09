// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The day-walking reference for stub years: a `fixed_date` year with a
//! `week_pattern` subdivision and `stub` (ADR-0024).
//!
//! Each fiscal year starts on `(y, month, day)`. The anchor's target is found
//! by walking forward from the year's first day to the first day that is
//! `(anchor month, anchor day)`; the anchor date is then picked by scanning
//! the six days on each side of the target for the day before `starts_on`.
//! Every day is labelled by walking the year: period 1 runs to the anchor
//! date, each later period ends after its number of seven-day runs, and the
//! last period runs to the end of the year. Nothing is shared with the crate.

use super::{Civil, NAMES, RefDay, RefPeriod, Walk, month_len};

#[derive(Clone, Debug)]
pub struct Stub {
    pub starts_on: &'static str,
    pub month: u32,
    /// 1 to 28, so that no `short_month` policy is needed.
    pub day: u32,
    pub anchor_month: u32,
    /// `None` means the month's last day.
    pub anchor_day: Option<u32>,
    pub rule: &'static str,
    pub periods: Vec<u32>,
    pub quarters: Vec<u32>,
}

/// The index of the last day of period 1 in the year whose first day is `first`.
fn anchor_end(walk: &Walk, s: &Stub, first: usize) -> usize {
    let mut t = first;
    loop {
        let c = walk.days[t];
        let d = s.anchor_day.unwrap_or(month_len(c.y, c.m));
        if c.m == s.anchor_month && c.d == d {
            break;
        }
        t += 1;
    }
    let pos = NAMES.iter().position(|n| *n == s.starts_on).unwrap();
    let qualifying = NAMES[(pos + 6) % 7];
    let hits = (t - 6..=t + 6).filter(|&i| walk.weekday[i] == qualifying);
    match s.rule {
        "last" => hits.filter(|&i| i <= t).max().unwrap(),
        "first" => hits.filter(|&i| i >= t).min().unwrap(),
        _ => hits.min_by_key(|&i| i.abs_diff(t)).unwrap(),
    }
}

/// The lengths in days of periods 1 and n of every stub year that starts in
/// 1892 to 2208.
pub fn stub_lengths(walk: &Walk, s: &Stub) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    for y in 1892..=2208 {
        let first = walk.at[&Civil {
            y,
            m: s.month,
            d: s.day,
        }];
        let next = walk.at[&Civil {
            y: y + 1,
            m: s.month,
            d: s.day,
        }];
        let end1 = anchor_end(walk, s, first);
        let interior: u32 = s.periods[1..s.periods.len() - 1].iter().sum();
        let last_start = end1 + 1 + 7 * interior as usize;
        out.push((end1 + 1 - first, next.saturating_sub(last_start)));
    }
    out
}

/// Labels every day from 1900-01-01 to 2200-12-31, numbering each year by its
/// first day's calendar year (`"start"`) or its last day's (`"end"`).
pub fn compute(walk: &Walk, s: &Stub, numbering: &str) -> Vec<RefDay> {
    let n_periods = s.periods.len() as u32;
    let quarter_of = |p: u32| {
        let mut seen = 0;
        for (qi, size) in s.quarters.iter().enumerate() {
            seen += size;
            if p <= seen {
                return qi as u32 + 1;
            }
        }
        unreachable!()
    };
    let from = walk.at[&Civil {
        y: 1900,
        m: 1,
        d: 1,
    }];
    let to = walk.at[&Civil {
        y: 2200,
        m: 12,
        d: 31,
    }];
    // (year first, year end, period, week) for every day of the walked years.
    let mut label: Vec<Option<(usize, usize, u32, u32)>> = vec![None; walk.days.len()];
    for y in 1898..=2201 {
        let first = walk.at[&Civil {
            y,
            m: s.month,
            d: s.day,
        }];
        let next = walk.at[&Civil {
            y: y + 1,
            m: s.month,
            d: s.day,
        }];
        let end1 = anchor_end(walk, s, first);
        let (mut period, mut week, mut days_in_period) = (1u32, 1u32, 0u32);
        #[allow(clippy::needless_range_loop)] // `i` also indexes the walk.
        for i in first..next {
            if i != first && walk.weekday[i] == s.starts_on {
                week += 1;
            }
            if i == end1 + 1 {
                period = 2;
                days_in_period = 0;
            } else if period > 1
                && period < n_periods
                && days_in_period == 7 * s.periods[period as usize - 1]
            {
                period += 1;
                days_in_period = 0;
            }
            days_in_period += 1;
            label[i] = Some((first, next, period, week));
        }
    }
    let span = |i: usize, same: &dyn Fn(usize) -> bool| {
        let (mut a, mut b) = (i, i + 1);
        while same(a - 1) {
            a -= 1;
        }
        while same(b) {
            b += 1;
        }
        (a, b)
    };
    let mut out = Vec::with_capacity(to - from + 1);
    for i in from..=to {
        let (first, next, period, week) = label[i].unwrap();
        let q = quarter_of(period);
        let pb = span(i, &|j| {
            label[j].is_some_and(|l| l.0 == first && l.2 == period)
        });
        let qb = span(i, &|j| {
            label[j].is_some_and(|l| l.0 == first && quarter_of(l.2) == q)
        });
        let wb = span(i, &|j| {
            label[j].is_some_and(|l| l.0 == first && l.3 == week)
        });
        let mk = |index: Option<u32>, (a, b): (usize, usize)| RefPeriod {
            index,
            start: walk.days[a],
            end_exclusive: walk.days[b],
            days: (b - a) as u32,
            weeks: None,
            has_extra_week: false,
        };
        let mut day_of_week = 1;
        let mut j = i;
        while walk.weekday[j] != s.starts_on {
            j -= 1;
            day_of_week += 1;
        }
        out.push(RefDay {
            date: walk.days[i],
            year_number: if numbering == "end" {
                walk.days[next - 1].y
            } else {
                walk.days[first].y
            },
            year: mk(None, (first, next)),
            quarter: mk(Some(q), qb),
            period: mk(Some(period), pb),
            week: mk(Some(week), wb),
            day_of_year: (i - first + 1) as u32,
            day_of_quarter: (i - qb.0 + 1) as u32,
            day_of_period: (i - pb.0 + 1) as u32,
            day_of_week,
        });
    }
    out
}
