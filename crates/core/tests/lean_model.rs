// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Compares the crate with the Lean model in `formal/` (ADR-0054) on seeded
//! random stage 1 definitions and dates. Each query is one line, a definition
//! and a date; both sides append their answer, and the lines must be equal.
//!
//! Ignored unless asked for, because it needs the model's executable:
//! `LEAN_COMPARE_BIN=formal/.lake/build/bin/compare cargo test --release -p
//! fiscalclock --test lean_model -- --ignored --nocapture`, after
//! `lake build compare` in `formal/`. `LEAN_COMPARE_LARGE=1` takes every
//! definition and more dates.

mod common;
#[allow(dead_code)]
mod reference;

use std::collections::BTreeSet;
use std::fs::File;
use std::process::Command;

use common::*;
use fiscalclock::{Date, ErrorCode, FiscalCalendar, Location};
use reference::cases::Rng;
use serde_json::{Value, json};

const SEED: u64 = 0x1EA4_0054;

#[derive(Clone, Copy)]
enum Year {
    Fixed {
        month: u32,
        day: u32,
        short: Option<&'static str>,
    },
    Week {
        edge: &'static str,
        month: u32,
        /// `None` is `"last"`.
        day: Option<u32>,
        rule: &'static str,
    },
}

#[derive(Clone, Copy)]
struct Def {
    year: Year,
    starts_on: &'static str,
}

impl Def {
    /// The words the model reads before the date.
    fn words(&self) -> String {
        let w = self.starts_on;
        match self.year {
            Year::Fixed { month, day, short } => {
                format!("fixed {month} {day} {} {w}", short.unwrap_or("none"))
            }
            Year::Week {
                edge,
                month,
                day,
                rule,
            } => {
                let day = day.map_or("last".into(), |d| d.to_string());
                format!("week {edge} {month} {day} {rule} {w}")
            }
        }
    }

    /// The crate's definition. The subdivision and naming do not change years
    /// or weeks, so any valid ones do.
    fn json(&self, year_number: &str) -> Value {
        match self.year {
            Year::Fixed { month, day, short } => fixed_date(
                month,
                day,
                short,
                self.starts_on,
                &[3, 3, 3, 3],
                year_number,
            ),
            Year::Week {
                edge,
                month,
                day,
                rule,
            } => week_based(
                self.starts_on,
                edge,
                month,
                day.map_or(json!("last"), |d| json!(d)),
                rule,
                &P454,
                &[3, 3, 3, 3],
                12,
                year_number,
            ),
        }
    }

    /// Builds the calendar with the first year numbering that validation
    /// accepts. `None` when it refuses all three, only ever for the numbering.
    fn calendar(&self) -> Option<FiscalCalendar> {
        ["start", "end", "majority"].into_iter().find_map(|rule| {
            match FiscalCalendar::from_json(&self.json(rule).to_string()) {
                Ok(cal) => Some(cal),
                Err(errors) => {
                    let numbering = errors.as_slice().iter().all(|e| {
                        matches!(
                            e.code,
                            ErrorCode::YearNumberCollision | ErrorCode::MajorityTie
                        )
                    });
                    assert!(numbering, "{}: {errors}", self.words());
                    None
                }
            }
        })
    }
}

/// Every `fixed_date` definition of stage 1: 12 months, days 1 to 31 with each
/// `short_month` where it applies, and 7 week starts.
fn fixed_definitions() -> Vec<Def> {
    let mut out = Vec::new();
    for starts_on in WEEKDAYS {
        for month in 1..=12 {
            for day in 1..=31 {
                let shorts: &[Option<&str>] = if day < 29 {
                    &[None]
                } else {
                    &[Some("clamp"), Some("next")]
                };
                for &short in shorts {
                    let year = Year::Fixed { month, day, short };
                    out.push(Def { year, starts_on });
                }
            }
        }
    }
    out
}

/// Every `week_based` definition: 12 months, 29 days, 7 week starts, 2 edges
/// and 3 rules.
fn week_definitions() -> Vec<Def> {
    let mut out = Vec::new();
    for starts_on in WEEKDAYS {
        for month in 1..=12 {
            for day in (1..=28).map(Some).chain([None]) {
                for edge in ["end", "start"] {
                    for rule in ["last", "first", "nearest"] {
                        let year = Year::Week {
                            edge,
                            month,
                            day,
                            rule,
                        };
                        out.push(Def { year, starts_on });
                    }
                }
            }
        }
    }
    out
}

/// `n` of the definitions, drawn without replacement.
fn sample(rng: &mut Rng, mut all: Vec<Def>, n: usize) -> Vec<Def> {
    for i in 0..n {
        let j = i + rng.below(all.len() - i);
        all.swap(i, j);
    }
    all.truncate(n);
    all
}

fn random_date(rng: &mut Rng) -> Date {
    let days = Date::MIN.days_until(Date::MAX) as usize + 1;
    Date::MIN.checked_add_days(rng.below(days) as i64).unwrap()
}

/// The days where mistakes show around the fiscal year of `loc`: its first and
/// last days and the days beyond them, and the ends of its first and last weeks.
fn edges(cal: &FiscalCalendar, loc: &Location, dates: &mut BTreeSet<Date>) {
    let (start, end) = (loc.year.start, loc.year.end_exclusive);
    let mut around = |d: Date| {
        dates.extend([d.checked_add_days(-1), Some(d)].into_iter().flatten());
    };
    around(start);
    around(end);
    around(cal.locate(start).unwrap().week.end_exclusive);
    around(cal.locate(loc.year.last_day()).unwrap().week.start);
}

/// The first or last supported fiscal year, found by stepping outwards from
/// `from` until the next year is `OUT_OF_RANGE`.
fn outermost(cal: &FiscalCalendar, from: &str, forwards: bool) -> Location {
    let mut loc = cal.locate(d(from)).unwrap();
    loop {
        let next = if forwards {
            Some(loc.year.end_exclusive)
        } else {
            loc.year.start.checked_add_days(-1)
        };
        match next.map(|n| cal.locate(n)) {
            Some(Ok(l)) => loc = l,
            _ => return loc,
        }
    }
}

fn dates(rng: &mut Rng, cal: &FiscalCalendar, years: usize, random: usize) -> BTreeSet<Date> {
    let mut out = BTreeSet::from([Date::MIN, d("0001-01-02"), d("9999-12-30"), Date::MAX]);
    edges(cal, &outermost(cal, "0003-07-01", false), &mut out);
    edges(cal, &outermost(cal, "9997-07-01", true), &mut out);
    for _ in 0..years {
        if let Ok(loc) = cal.locate(random_date(rng)) {
            edges(cal, &loc, &mut out);
        }
    }
    out.extend((0..random).map(|_| random_date(rng)));
    out
}

fn answer(cal: &FiscalCalendar, date: Date) -> String {
    match cal.locate(date) {
        Ok(l) => format!(
            "{} {} {} {} {}",
            l.year.start,
            l.year.end_exclusive,
            l.week.index.unwrap(),
            l.week.start,
            l.week.end_exclusive
        ),
        Err(e) => {
            assert_eq!(e.code, ErrorCode::OutOfRange, "{e}");
            "OUT_OF_RANGE".into()
        }
    }
}

/// Fails on any difference between the two lists of answered queries, naming
/// the first twenty.
fn compare(core: &[String], model: &[&str]) -> Result<(), String> {
    let differences: Vec<String> = core
        .iter()
        .zip(model)
        .filter(|(c, m)| c != *m)
        .map(|(c, m)| format!("core:  {c}\nmodel: {m}"))
        .collect();
    if differences.is_empty() && core.len() == model.len() {
        return Ok(());
    }
    Err(format!(
        "{} of {} queries differ, and the model answered {}\n{}",
        differences.len(),
        core.len(),
        model.len(),
        differences[..differences.len().min(20)].join("\n")
    ))
}

#[test]
#[ignore = "needs the Lean executable; .github/workflows/lean.yml runs it"]
fn the_core_agrees_with_the_lean_model() {
    let bin = std::env::var("LEAN_COMPARE_BIN").expect("set LEAN_COMPARE_BIN");
    let large = std::env::var("LEAN_COMPARE_LARGE").is_ok_and(|v| v == "1");
    let mut rng = Rng::new(SEED);
    let (mut fixed, mut week) = (fixed_definitions(), week_definitions());
    let (years, random) = if large {
        (6, 12)
    } else {
        fixed = sample(&mut rng, fixed, 400);
        week = sample(&mut rng, week, 800);
        (4, 10)
    };
    let (fixed_count, week_count) = (fixed.len(), week.len());

    let mut core = Vec::new();
    let mut queries = String::new();
    let mut skipped = Vec::new();
    for def in fixed.into_iter().chain(week) {
        let words = def.words();
        let Some(cal) = def.calendar() else {
            skipped.push(words);
            continue;
        };
        for date in dates(&mut rng, &cal, years, random) {
            let query = format!("{words} {date}");
            core.push(format!("{query} {}", answer(&cal, date)));
            queries.push_str(&query);
            queries.push('\n');
        }
    }

    let out_of_range = core.iter().filter(|l| l.ends_with("OUT_OF_RANGE")).count();
    println!(
        "seed {SEED:#x}: {fixed_count} fixed_date and {week_count} week_based definitions, \
         {} queries, {out_of_range} of them OUT_OF_RANGE",
        core.len()
    );
    println!(
        "{} definitions skipped because every year_number was refused",
        skipped.len()
    );
    for words in &skipped {
        println!("skipped: {words}");
    }

    let path = concat!(env!("CARGO_TARGET_TMPDIR"), "/lean-queries.txt");
    std::fs::write(path, queries).unwrap();
    let out = Command::new(bin)
        .stdin(File::open(path).unwrap())
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let text = String::from_utf8(out.stdout).unwrap();
    let mut model: Vec<&str> = text.lines().collect();
    if let Err(report) = compare(&core, &model) {
        panic!("{report}");
    }

    // Negative control: one altered answer must make the comparison fail.
    let i = model
        .iter()
        .position(|l| !l.ends_with("OUT_OF_RANGE"))
        .unwrap();
    let mut altered = model[i].to_string();
    let last = altered.pop().unwrap();
    altered.push(if last == '1' { '2' } else { '1' });
    model[i] = &altered;
    let report = compare(&core, &model).unwrap_err();
    println!("negative control failed as expected: {report}");
}
