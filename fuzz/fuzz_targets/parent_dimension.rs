// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `parent`, `dimension` and `dimension_csv` on a conformance vector's
//! definition, with period coordinates and date ranges taken from the input.
//! Besides the JSON API contract, a parent that `period` and `parent` both
//! return must contain its child, and a `dimension` that succeeds has one row
//! per day of its range, as has `dimension_csv` after its header.
#![no_main]

use fiscalclock::Date;
use libfuzzer_sys::arbitrary::Unstructured;
use libfuzzer_sys::fuzz_target;
use serde_json::{Value, json};

fn coordinate(u: &mut Unstructured) -> Value {
    match u.int_in_range(0..=9u8).unwrap_or(0) {
        0 => Value::Null,
        1 => Value::from(u.arbitrary::<i64>().unwrap_or(0)),
        2 => Value::from(u.arbitrary::<String>().unwrap_or_default()),
        3 => Value::from(u.arbitrary::<f64>().unwrap_or(0.5)),
        4..=5 => Value::from(u.int_in_range(-2..=10_001i64).unwrap_or(2025)),
        _ => Value::from(u.int_in_range(-1..=70i64).unwrap_or(1)),
    }
}

fn date(u: &mut Unstructured) -> String {
    format!(
        "{:04}-{:02}-{:02}",
        u.int_in_range(0..=10_000).unwrap_or(2025),
        u.int_in_range(0..=13).unwrap_or(1),
        u.int_in_range(0..=32).unwrap_or(1)
    )
}

// Reading the vectors takes seconds in an instrumented build; outside the timed run.
fuzz_target!(init: { fiscalclock_fuzz::definitions(); }, |data: &[u8]| {
    let mut u = Unstructured::new(data);
    let defs = fiscalclock_fuzz::definitions();
    let text = defs[u.choose_index(defs.len()).unwrap_or(0)].to_string();
    let Ok(cal) = fiscalclock::FiscalCalendar::from_json(&text) else {
        return;
    };

    let level = *u
        .choose(&["year", "quarter", "period", "week", "day", ""])
        .unwrap_or(&"year");
    let mut period = json!({"level": level, "year": coordinate(&mut u), "index": coordinate(&mut u)});
    if u.ratio(1u8, 8).unwrap_or(false) {
        fiscalclock_fuzz::mutate(&mut period, &mut u);
    }
    let child = cal.call_json("period", &json!({"period": period}).to_string());
    let parent = cal.call_json("parent", &json!({"period": period}).to_string());
    fiscalclock_fuzz::check(&child);
    fiscalclock_fuzz::check(&parent);
    let (child, parent): (Value, Value) = (
        serde_json::from_str(&child).unwrap(),
        serde_json::from_str(&parent).unwrap(),
    );
    if child.get("errors").is_none() && parent.get("errors").is_none() {
        let ends = |p: &Value| (p["start"].as_str().unwrap().to_owned(), p["end_exclusive"].as_str().unwrap().to_owned());
        let ((cs, ce), (ps, pe)) = (ends(&child), ends(&parent));
        assert!(ps <= cs && ce <= pe, "parent {parent} does not contain {child}");
    }

    // A range from a parsable start a few days long, or two arbitrary dates.
    // Long ranges are valid up to 146,097 days, but each costs seconds in an
    // instrumented build and can pass the 10-second timeout, so they are
    // skipped. A range over the limit, or with an end outside the calendar's
    // years, is an error and returns at once.
    let start = date(&mut u);
    let days = u.int_in_range(-2..=800i64).unwrap_or(7);
    let end = match Date::parse_iso(&start).and_then(|d| d.checked_add_days(days)) {
        Some(end) if u.ratio(7u8, 8).unwrap_or(true) => end.to_string(),
        _ => date(&mut u),
    };
    if let (Some(s), Some(e)) = (Date::parse_iso(&start), Date::parse_iso(&end))
        && (3_001..=146_097).contains(&s.days_until(e))
        && cal.locate(s).is_ok()
        && e.checked_add_days(-1).is_some_and(|last| cal.locate(last).is_ok())
    {
        return;
    }
    let args = json!({"start": start, "end_exclusive": end}).to_string();
    for op in ["dimension", "dimension_csv"] {
        let out = cal.call_json(op, &args);
        fiscalclock_fuzz::check(&out);
        let (Some(s), Some(e)) = (Date::parse_iso(&start), Date::parse_iso(&end)) else {
            continue;
        };
        let rows = match serde_json::from_str::<Value>(&out).unwrap() {
            Value::Array(rows) => rows.len(),
            Value::String(csv) => csv.lines().count() - 1,
            _ => continue,
        };
        assert_eq!(rows as i64, i64::from(s.days_until(e)), "{op} {args}");
    }
});
