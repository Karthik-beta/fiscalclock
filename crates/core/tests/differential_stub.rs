// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Compares the crate with the day-walking reference for stub years: a
//! `fixed_date` year with a `week_pattern` subdivision and `stub` (ADR-0024).
//! For every generated definition the crate accepts, `locate` must agree with
//! the reference on every day from 1900 to 2200, and the reference must find
//! both stub periods within the seven-day bound in every walked year. A
//! definition the crate refuses must be refused with `STUB_OUT_OF_BOUNDS`.
//!
//! The generator draws the anchors with the crate's `Date` (they are inputs,
//! not expected values); the reference labels the days by walking.

mod common;
#[allow(dead_code)]
mod reference;

use common::WEEKDAYS;
use fiscalclock::{Date, ErrorCode, FiscalCalendar, Level, Period};
use reference::stub::Stub;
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

const PATTERNS: [(&[u32], &[u32]); 5] = [
    (&[13, 13, 13, 13], &[1, 1, 1, 1]),
    (&[4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5], &[3, 3, 3, 3]),
    (&[4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], &[3, 3, 3, 3]),
    (&[5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 4], &[3, 3, 3, 3]),
    (&[4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4], &[3, 3, 3, 4]),
];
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

fn cases() -> Vec<(Stub, Value)> {
    let mut rng = Rng(0x5eed_0024);
    let mut out = Vec::new();
    for _ in 0..80 {
        let starts_on = WEEKDAYS[rng.int(0, 6) as usize];
        let month = rng.int(1, 12) as u32;
        let day = rng.int(1, 28) as u32;
        let (periods, quarters) = PATTERNS[rng.int(0, 4) as usize];
        // A target near the end of period 1's nominal length, some days either way.
        let target = Date::from_ymd(2001, month, day)
            .unwrap()
            .checked_add_days(i64::from(7 * periods[0]) + rng.int(-4, 4))
            .unwrap();
        let (_, anchor_month, d) = target.ymd();
        let anchor_day = if rng.int(0, 5) == 0 || d > 28 {
            None
        } else {
            Some(d)
        };
        let rule = RULES[rng.int(0, 2) as usize];
        let stub = Stub {
            starts_on,
            month,
            day,
            anchor_month,
            anchor_day,
            rule,
            periods: periods.to_vec(),
            quarters: quarters.to_vec(),
        };
        let definition = json!({
            "spec_version": 1,
            "year": {"type": "fixed_date", "start": {"month": month, "day": day}},
            "week": {"starts_on": starts_on, "numbering": "contains_start"},
            "subdivision": {
                "type": "week_pattern",
                "periods": periods,
                "quarters": quarters,
                "stub": {
                    "anchor": {
                        "month": anchor_month,
                        "day": anchor_day.map_or(json!("last"), |d| json!(d)),
                        "rule": rule
                    },
                    "absorb": "first_and_last"
                }
            },
            "naming": common::naming("start")
        });
        out.push((stub, definition));
    }
    out
}

#[test]
fn stub_years_match_the_day_walking_reference() {
    let walk = Walk::new();
    let (mut compared, mut refused) = (0, 0);
    for (stub, base) in cases() {
        for numbering in ["start", "end"] {
            let mut definition = base.clone();
            definition["naming"]["schemes"]["fy"]["year_number"] = json!(numbering);
            match FiscalCalendar::from_json(&definition.to_string()) {
                Ok(cal) => {
                    let nominal = |k: usize| 7 * stub.periods[k] as usize;
                    let last = stub.periods.len() - 1;
                    for (first, final_) in reference::stub::stub_lengths(&walk, &stub) {
                        assert!(first > 0 && first.abs_diff(nominal(0)) < 7, "{definition}");
                        assert!(
                            final_ > 0 && final_.abs_diff(nominal(last)) < 7,
                            "{definition}"
                        );
                    }
                    for want in reference::stub::compute(&walk, &stub, numbering) {
                        let date = Date::from_ymd(want.date.y, want.date.m, want.date.d).unwrap();
                        let l = cal.locate(date).unwrap();
                        let got = (
                            l.year.year,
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
                            want.year_number,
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
                    let codes: Vec<_> = errors.as_slice().iter().map(|e| e.code).collect();
                    assert_eq!(codes, [ErrorCode::StubOutOfBounds], "{definition}");
                    // The year the message names lies in the supported range,
                    // whose last full year ends by 9999-12-30.
                    let message = &errors.as_slice()[0].message;
                    let dates: Vec<Date> = message
                        .split(|c: char| !c.is_ascii_digit() && c != '-')
                        .filter_map(Date::parse_iso)
                        .collect();
                    assert_eq!(dates.len(), 2, "{message}");
                    let (lo, hi) = (
                        Date::from_ymd(1, 1, 2).unwrap(),
                        Date::from_ymd(9999, 12, 30).unwrap(),
                    );
                    assert!(dates[0] >= lo && dates[1] <= hi, "{message}");
                    refused += 1;
                }
            }
        }
    }
    eprintln!("differential_stub: {compared} compared day by day, {refused} refused");
    assert!(compared >= 40, "{compared} compared");
}

/// Children tile their parent at every level, weeks nest in periods, and
/// `parse(format(p))` returns `p`, over the whole supported range.
#[test]
fn stub_years_tile_nest_and_round_trip() {
    let mut checked = 0;
    for (_, definition) in cases() {
        let Ok(cal) = FiscalCalendar::from_json(&definition.to_string()) else {
            continue;
        };
        let year_at = |d: &str| cal.locate(Date::parse_iso(d).unwrap()).unwrap().year;
        let years = [
            year_at("0002-12-31"),
            year_at("2026-06-01"),
            year_at("9998-01-01"),
        ];
        for year in &years {
            for (parent, level) in [
                (*year, Level::Quarter),
                (*year, Level::Period),
                (*year, Level::Week),
            ]
            .into_iter()
            .chain(
                cal.children(year, Level::Period)
                    .unwrap()
                    .into_iter()
                    .map(|p| (p, Level::Week)),
            ) {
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
