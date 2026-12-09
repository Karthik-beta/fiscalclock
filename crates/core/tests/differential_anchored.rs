// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Compares the crate with the day-walking reference for `anchored`
//! subdivisions (ADR-0033). For every generated definition the crate accepts,
//! `locate` must agree with the reference on every day from 1900 to 2200, and
//! the reference must find no conflicting year. A definition the crate
//! refuses must be refused with one `RULE_CONFLICT`, whose details list
//! exactly the conflicting years the reference finds in the walked range.

mod common;
#[allow(dead_code)]
mod reference;

use common::WEEKDAYS;
use fiscalclock::{Date, Details, ErrorCode, FiscalCalendar, Level, Period};
use reference::anchored::Anchored;
use reference::{Civil, RefPeriod, Walk};
use serde_json::{Value, json};

/// A small deterministic generator (xorshift), so the cases are the same on every run.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }

    /// A number in `lo..=hi`.
    fn int(&mut self, lo: i64, hi: i64) -> i64 {
        lo + (self.next() % (hi - lo + 1) as u64) as i64
    }
}

const RULES: [&str; 3] = ["last", "first", "nearest"];

fn civil(d: Date) -> Civil {
    let (y, m, d) = d.ymd();
    Civil { y, m, d }
}

fn as_ref(p: &Period) -> RefPeriod {
    RefPeriod {
        index: p.index,
        start: civil(p.start),
        end_exclusive: civil(p.end_exclusive),
        days: p.days,
        weeks: p.weeks,
        has_extra_week: p.has_extra_week,
    }
}

/// Definitions whose year anchor is often, but not always, consistent with
/// the period anchors: the year ends on the anchor rule applied to the last
/// target month, sometimes with a different day or rule.
fn cases() -> Vec<(Anchored, Value)> {
    let mut rng = Rng(0x5eed_0033);
    let mut out = Vec::new();
    for _ in 0..80 {
        let starts_on = WEEKDAYS[rng.int(0, 6) as usize];
        let year_end = rng.int(1, 12) as u32;
        let twelve = rng.int(0, 1) == 0;
        let step = if twelve { 1 } else { 3 };
        let n = if twelve { 12 } else { 4 };
        let months: Vec<u32> = (1..=n)
            .map(|k| (year_end + step * k - 1) % 12 + 1)
            .collect();
        let anchor_day = if rng.int(0, 2) == 0 {
            Some(rng.int(1, 28) as u32)
        } else {
            None
        };
        let anchor_rule = RULES[rng.int(0, 2) as usize];
        let (day, rule) = if rng.int(0, 3) == 0 {
            (Some(rng.int(1, 28) as u32), RULES[rng.int(0, 2) as usize])
        } else {
            (anchor_day, anchor_rule)
        };
        let quarters: Vec<u32> = if twelve {
            vec![3, 3, 3, 3]
        } else {
            vec![1, 1, 1, 1]
        };
        let a = Anchored {
            starts_on,
            edge_end: true,
            month: year_end,
            day,
            rule,
            months: months.clone(),
            anchor_day,
            anchor_rule,
            quarters: quarters.clone(),
        };
        let day_json = |d: Option<u32>| d.map_or(json!("last"), |d| json!(d));
        let definition = json!({
            "spec_version": 1,
            "year": {"type": "week_based", "anchor": {"month": year_end, "day": day_json(day), "rule": rule, "edge": "end"}},
            "week": {"starts_on": starts_on, "numbering": "contains_start"},
            "subdivision": {
                "type": "anchored",
                "months": months,
                "anchor": {"day": day_json(anchor_day), "rule": anchor_rule},
                "quarters": quarters
            },
            "naming": common::naming("majority")
        });
        out.push((a, definition));
    }
    out
}

#[test]
fn anchored_subdivisions_match_the_day_walking_reference() {
    let walk = Walk::new();
    let (mut compared, mut refused) = (0, 0);
    for (a, definition) in cases() {
        let conflicts = reference::anchored::conflicts(&walk, &a);
        match FiscalCalendar::from_json(&definition.to_string()) {
            Ok(cal) => {
                assert!(conflicts.is_empty(), "{definition}");
                for want in reference::anchored::compute(&walk, &a, "start") {
                    let date = Date::from_ymd(want.date.y, want.date.m, want.date.d).unwrap();
                    let l = cal.locate(date).unwrap();
                    let got = (
                        as_ref(&l.year),
                        as_ref(&l.quarter),
                        as_ref(&l.period),
                        as_ref(&l.week),
                        (
                            l.day_of_year,
                            l.day_of_quarter,
                            l.day_of_period,
                            l.day_of_week,
                        ),
                    );
                    let exp = (
                        want.year,
                        want.quarter,
                        want.period,
                        want.week,
                        (
                            want.day_of_year,
                            want.day_of_quarter,
                            want.day_of_period,
                            want.day_of_week,
                        ),
                    );
                    assert_eq!(got, exp, "{date} under {definition}");
                }
                compared += 1;
            }
            Err(errors) => {
                let errors = errors.as_slice();
                assert_eq!(errors.len(), 1, "{definition}");
                let e = &errors[0];
                if e.code != ErrorCode::RuleConflict {
                    // A year anchor and naming that collide are refused by year numbering.
                    assert!(
                        matches!(
                            e.code,
                            ErrorCode::YearNumberCollision | ErrorCode::MajorityTie
                        ),
                        "{definition}: {e:?}"
                    );
                    continue;
                }
                assert_eq!(e.path, "subdivision.anchor");
                let Some(Details::Conflicts(years)) = &e.details else {
                    panic!("no details: {definition}");
                };
                // The reference walks the years its rule opens in 1892 to 2208.
                assert!(!conflicts.is_empty(), "{definition}");
                let (lo, hi) = (conflicts[0], conflicts[conflicts.len() - 1]);
                let walked: Vec<Civil> = years
                    .iter()
                    .map(|y| civil(y.start))
                    .filter(|c| (lo..=hi).contains(c))
                    .collect();
                assert!(
                    walked == conflicts,
                    "{} against {} years: {definition}",
                    walked.len(),
                    conflicts.len()
                );
                assert_whole_range(years, &definition);
                refused += 1;
            }
        }
    }
    eprintln!("differential_anchored: {compared} compared day by day, {refused} refused");
    assert!(
        compared >= 20 && refused >= 10,
        "{compared} compared, {refused} refused"
    );
}

/// The listed years all lie in the supported range, from 0001-01-02 to
/// 9999-12-31, and repeat every 400 years: the Gregorian calendar repeats
/// its dates and weekdays every 146,097 days, which is 20,871 weeks, so a year
/// that conflicts has a twin 400 years away whenever that twin is in range.
fn assert_whole_range(years: &[fiscalclock::RuleConflict], definition: &Value) {
    const CYCLE: i64 = 146_097;
    let (lo, hi) = (
        Date::from_ymd(1, 1, 2).unwrap(),
        Date::from_ymd(9999, 12, 31).unwrap(),
    );
    let starts: std::collections::HashSet<Date> = years.iter().map(|y| y.start).collect();
    for y in years {
        assert!(
            y.start >= lo && y.end_exclusive <= hi,
            "{y:?} under {definition}"
        );
        for shift in [-CYCLE, CYCLE] {
            let (Some(start), Some(end)) = (
                y.start.checked_add_days(shift),
                y.end_exclusive.checked_add_days(shift),
            ) else {
                continue;
            };
            if start >= lo && end <= hi {
                assert!(
                    starts.contains(&start),
                    "{start} missing, twin of {y:?}, under {definition}"
                );
            }
        }
    }
}

/// Children tile their parent at every level, weeks nest in periods, and
/// `parse(format(p))` returns `p`, over the whole supported range.
#[test]
fn anchored_subdivisions_tile_nest_and_round_trip() {
    let mut checked = 0;
    for (_, definition) in cases() {
        let Ok(cal) = FiscalCalendar::from_json(&definition.to_string()) else {
            continue;
        };
        let year_at = |d: &str| cal.locate(Date::parse_iso(d).unwrap()).unwrap().year;
        for year in [
            year_at("0003-06-01"),
            year_at("2026-06-01"),
            year_at("9998-06-01"),
        ] {
            let periods = cal.children(&year, Level::Period).unwrap();
            for (parent, level) in [
                (year, Level::Quarter),
                (year, Level::Period),
                (year, Level::Week),
            ]
            .into_iter()
            .chain(periods.into_iter().map(|p| (p, Level::Week)))
            {
                let kids = cal.children(&parent, level).unwrap();
                assert_eq!(kids[0].start, parent.start, "{definition}");
                assert_eq!(
                    kids.last().unwrap().end_exclusive,
                    parent.end_exclusive,
                    "{definition}"
                );
                for w in kids.windows(2) {
                    assert_eq!(w[0].end_exclusive, w[1].start, "{definition}");
                }
                for k in &kids {
                    assert_eq!(k.days % 7, 0, "{definition}");
                    assert!(cal.parent(k).unwrap().start <= k.start);
                    let label = cal.format(k, None).unwrap();
                    assert_eq!(&cal.parse(&label).unwrap(), k, "{label} under {definition}");
                }
            }
        }
        checked += 1;
    }
    assert!(checked >= 20, "{checked} checked");
}
