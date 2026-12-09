// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The day-walking reference for `anchored` subdivisions (ADR-0033).
//!
//! The fiscal years come from the week-based reference
//! ([`super::rule_year_start`]). Inside each year, each target is found by
//! walking forward, one day at a time, to the next day in the target month
//! whose day number is the anchor's; the period end is then picked by
//! scanning the six days on each side of the target for the day before
//! `starts_on`. Every day is labelled by walking the year. Nothing is shared
//! with the crate.

use super::{Civil, NAMES, RefDay, RefPeriod, Shape, Walk, month_len, rule_year_start};

#[derive(Clone, Debug)]
pub struct Anchored {
    pub starts_on: &'static str,
    pub edge_end: bool,
    pub month: u32,
    /// `None` means the month's last day.
    pub day: Option<u32>,
    pub rule: &'static str,
    pub months: Vec<u32>,
    /// `None` means the month's last day.
    pub anchor_day: Option<u32>,
    pub anchor_rule: &'static str,
    pub quarters: Vec<u32>,
}

impl Anchored {
    fn year_shape(&self) -> Shape {
        Shape::Week {
            starts_on: self.starts_on,
            edge_end: self.edge_end,
            month: self.month,
            day: self.day,
            rule: self.rule,
            periods: Vec::new(),
            quarters: Vec::new(),
            extra: 0,
        }
    }
}

/// The index of the day after each period's last day, in the year whose
/// first day is `first`.
fn period_ends(walk: &Walk, a: &Anchored, first: usize) -> Vec<usize> {
    let pos = NAMES.iter().position(|n| *n == a.starts_on).unwrap();
    let qualifying = NAMES[(pos + 6) % 7];
    let mut out = Vec::new();
    let mut t = first;
    for (k, &m) in a.months.iter().enumerate() {
        if k > 0 {
            t += 1;
        }
        loop {
            let c = walk.days[t];
            if c.m == m && c.d == a.anchor_day.unwrap_or(month_len(c.y, c.m)) {
                break;
            }
            t += 1;
        }
        let hits = (t - 6..=t + 6).filter(|&i| walk.weekday[i] == qualifying);
        let end = match a.anchor_rule {
            "last" => hits.filter(|&i| i <= t).max().unwrap(),
            "first" => hits.filter(|&i| i >= t).min().unwrap(),
            _ => hits.min_by_key(|&i| i.abs_diff(t)).unwrap(),
        };
        out.push(end + 1);
    }
    out
}

/// The years, by their first day, that start in 1892 to 2208 and whose
/// last period does not end with the year or whose periods are not all
/// non-empty: the reference's `RULE_CONFLICT`.
pub fn conflicts(walk: &Walk, a: &Anchored) -> Vec<Civil> {
    let shape = a.year_shape();
    let mut out = Vec::new();
    for y in 1892..=2208 {
        let first = rule_year_start(walk, &shape, y).unwrap();
        let next = rule_year_start(walk, &shape, y + 1).unwrap();
        let ends = period_ends(walk, a, first);
        let mut prev = first;
        let mut bad = *ends.last().unwrap() != next;
        for &e in &ends {
            bad |= e <= prev;
            prev = e;
        }
        if bad {
            out.push(walk.days[first]);
        }
    }
    out
}

/// Labels every day from 1900-01-01 to 2200-12-31, numbering each year by
/// its first day's calendar year (`"start"`) or its last day's (`"end"`).
/// Only for a definition without conflicts.
pub fn compute(walk: &Walk, a: &Anchored, numbering: &str) -> Vec<RefDay> {
    let shape = a.year_shape();
    let quarter_of = |p: u32| {
        let mut seen = 0;
        for (qi, size) in a.quarters.iter().enumerate() {
            seen += size;
            if p <= seen {
                return qi as u32 + 1;
            }
        }
        unreachable!()
    };
    let at = |y, m, d| walk.at[&Civil { y, m, d }];
    let (from, to) = (at(1900, 1, 1), at(2200, 12, 31));
    let mut label: Vec<Option<(usize, usize, u32, u32)>> = vec![None; walk.days.len()];
    for y in 1898..=2202 {
        let first = rule_year_start(walk, &shape, y).unwrap();
        let next = rule_year_start(walk, &shape, y + 1).unwrap();
        let ends = period_ends(walk, a, first);
        let (mut period, mut week) = (1u32, 1u32);
        #[allow(clippy::needless_range_loop)] // `i` also indexes the walk.
        for i in first..next {
            if i != first && walk.weekday[i] == a.starts_on {
                week += 1;
            }
            while i >= ends[period as usize - 1] {
                period += 1;
            }
            label[i] = Some((first, next, period, week));
        }
    }
    let span = |i: usize, same: &dyn Fn(usize) -> bool| {
        let (mut lo, mut hi) = (i, i + 1);
        while same(lo - 1) {
            lo -= 1;
        }
        while same(hi) {
            hi += 1;
        }
        (lo, hi)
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
        let mk = |index: Option<u32>, (lo, hi): (usize, usize)| RefPeriod {
            index,
            start: walk.days[lo],
            end_exclusive: walk.days[hi],
            days: (hi - lo) as u32,
            weeks: Some((hi - lo) as u32 / 7),
            has_extra_week: false,
        };
        let mut day_of_week = 1;
        let mut j = i;
        while walk.weekday[j] != a.starts_on {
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
