// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Metamorphic tests (ADR-0040): each changes an input in a way whose effect
//! on the output is known without knowing the output, and checks that effect.
//! They need no expected values, so they run on every valid definition in
//! `conformance/vectors/`, including history, table, stub and anchored ones.
//!
//! - Canonical form: the definition written with its keys in reverse order and
//!   extra whitespace, and its canonical form, give the same `calendar_id` and
//!   the same results, and the canonical form of the canonical form is itself.
//! - 400-year shift: 400 Gregorian years are 146,097 days, exactly 20,871
//!   weeks, so in a calendar whose boundaries come only from rules (no
//!   `exceptions`, no table) a date 146,097 days later falls in the periods
//!   400 years later, with the same indexes.
//! - `shift` composition: shifting by `a` and then by `b` equals shifting by
//!   `a + b`.
//! - `dimension` against `locate`: each row of a date range locates its day.

mod common;

use std::path::Path;
use std::sync::OnceLock;

use fiscalclock::{Date, FiscalCalendar, Location, Period};
use proptest::prelude::*;
use serde_json::Value;

/// 400 Gregorian years in days.
const CYCLE: i64 = 146_097;

struct Case {
    definition: Value,
    cal: FiscalCalendar,
}

/// Every distinct valid definition in `conformance/vectors/`, read once.
fn cases() -> &'static [Case] {
    static CASES: OnceLock<Vec<Case>> = OnceLock::new();
    CASES.get_or_init(|| {
        let mut files = Vec::new();
        collect(
            &Path::new(env!("CARGO_MANIFEST_DIR")).join("../../conformance/vectors"),
            &mut files,
        );
        files.sort();
        let mut out: Vec<Case> = Vec::new();
        for file in files {
            let vector: Value =
                serde_json::from_str(&std::fs::read_to_string(&file).unwrap()).unwrap();
            let definition = vector["definition"].clone();
            let Ok(cal) = FiscalCalendar::from_json(&definition.to_string()) else {
                continue;
            };
            if !out.iter().any(|c| c.cal.calendar_id() == cal.calendar_id()) {
                out.push(Case { definition, cal });
            }
        }
        assert!(out.len() > 50, "only {} valid definitions found", out.len());
        out
    })
}

fn collect(dir: &Path, out: &mut Vec<std::path::PathBuf>) {
    for entry in std::fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        if path.is_dir() {
            collect(&path, out);
        } else if path.extension().is_some_and(|e| e == "json") {
            out.push(path);
        }
    }
}

/// True when every boundary of the calendar comes from a rule.
fn rules_only(definition: &Value) -> bool {
    definition.get("exceptions").is_none_or(Value::is_null)
        && definition["year"]["type"] != "table"
        && definition["subdivision"]["type"] != "table"
}

/// `v` as JSON text with object keys in reverse order and extra whitespace.
fn reversed(v: &Value) -> String {
    match v {
        Value::Object(m) => {
            let members: Vec<String> = m
                .iter()
                .rev()
                .map(|(k, v)| format!("\n  {} :\t{}", Value::from(k.as_str()), reversed(v)))
                .collect();
            format!("{{ {} }}", members.join(" ,"))
        }
        Value::Array(a) => {
            let items: Vec<String> = a.iter().map(reversed).collect();
            format!("[ {} ]", items.join(" , "))
        }
        _ => v.to_string(),
    }
}

fn levels(loc: &Location) -> [Period; 4] {
    [loc.year, loc.quarter, loc.period, loc.week]
}

fn any_case() -> impl Strategy<Value = usize> {
    0..cases().len()
}

fn date_1900_to_2200() -> impl Strategy<Value = Date> {
    let first = Date::from_ymd(1900, 1, 1).unwrap();
    let span = first.days_until(Date::from_ymd(2200, 12, 31).unwrap());
    (0..=span).prop_map(move |n| first.checked_add_days(i64::from(n)).unwrap())
}

proptest! {
    #![proptest_config(common::proptest_config(256))]

    #[test]
    fn key_order_whitespace_and_canonical_form_change_nothing(i in any_case(), date in date_1900_to_2200()) {
        let case = &cases()[i];
        let canonical = case.cal.canonical_json();
        let from_canonical = FiscalCalendar::from_json(canonical).unwrap();
        let from_reversed = FiscalCalendar::from_json(&reversed(&case.definition)).unwrap();
        prop_assert_eq!(from_canonical.canonical_json(), canonical);
        prop_assert_eq!(from_reversed.canonical_json(), canonical);
        prop_assert_eq!(from_canonical.calendar_id(), case.cal.calendar_id());
        prop_assert_eq!(from_reversed.calendar_id(), case.cal.calendar_id());
        let want = case.cal.locate(date);
        prop_assert_eq!(&from_canonical.locate(date), &want);
        prop_assert_eq!(&from_reversed.locate(date), &want);
        if let Ok(loc) = want {
            for p in levels(&loc) {
                prop_assert_eq!(from_canonical.format(&p, None), case.cal.format(&p, None));
            }
        }
    }

    #[test]
    fn a_date_400_years_later_falls_in_the_periods_400_years_later(i in any_case(), date in date_1900_to_2200()) {
        let case = &cases()[i];
        prop_assume!(rules_only(&case.definition));
        let later = date.checked_add_days(CYCLE).unwrap();
        let (now, then) = (case.cal.locate(date).unwrap(), case.cal.locate(later).unwrap());
        for (p, q) in levels(&now).into_iter().zip(levels(&then)) {
            prop_assert_eq!(q.year, p.year + 400, "{:?} then {:?}", p, q);
            prop_assert_eq!(q.index, p.index);
            prop_assert_eq!(q.start, p.start.checked_add_days(CYCLE).unwrap());
            prop_assert_eq!(q.end_exclusive, p.end_exclusive.checked_add_days(CYCLE).unwrap());
        }
        prop_assert_eq!(then.day_of_year, now.day_of_year);
        prop_assert_eq!(then.day_of_week, now.day_of_week);
    }

    #[test]
    fn shift_by_a_then_b_is_shift_by_a_plus_b(
        i in any_case(),
        date in date_1900_to_2200(),
        a in -60i64..=60,
        b in -60i64..=60,
    ) {
        let cal = &cases()[i].cal;
        let Ok(loc) = cal.locate(date) else { return Ok(()) };
        for p in levels(&loc) {
            // A table calendar ends; past its end `shift` is an error.
            if let Ok(first) = cal.shift(&p, a) {
                prop_assert_eq!(cal.shift(&first, b).ok(), cal.shift(&p, a + b).ok(), "{:?} by {} then {}", p, a, b);
            }
        }
    }

    #[test]
    fn dimension_rows_locate_their_days(i in any_case(), date in date_1900_to_2200(), days in 1i64..=40) {
        let cal = &cases()[i].cal;
        let end = date.checked_add_days(days).unwrap();
        let Ok(rows) = cal.dimension(date, end) else {
            // Only a range a table calendar does not cover is refused.
            prop_assert!(cal.locate(date).is_err() || cal.locate(end.checked_add_days(-1).unwrap()).is_err());
            return Ok(());
        };
        prop_assert_eq!(rows.len() as i64, days);
        for (k, row) in rows.iter().enumerate() {
            let day = date.checked_add_days(k as i64).unwrap();
            prop_assert_eq!(&row.location, &cal.locate(day).unwrap());
        }
    }
}
