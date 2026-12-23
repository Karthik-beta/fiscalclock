// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `infer` on arbitrary text, and on lists of dates that are often month ends
//! or a whole number of weeks apart, so that some definitions fit.
#![no_main]

use fiscalclock::Date;
use libfuzzer_sys::arbitrary::Unstructured;
use libfuzzer_sys::fuzz_target;
use serde_json::{Value, json};

fn dates(u: &mut Unstructured, first: Date) -> Vec<String> {
    let mut date = first;
    let mut out = Vec::new();
    for _ in 0..u.int_in_range(0..=6u8).unwrap_or(1) {
        out.push(date.to_string());
        let step = match u.int_in_range(0..=5u8).unwrap_or(0) {
            0 => 364,
            1 => 371,
            2 => 91,
            3 => 84,
            4 => 365,
            _ => u.int_in_range(-400..=400_000).unwrap_or(1),
        };
        date = date.checked_add_days(step).unwrap_or(first);
    }
    out
}

fuzz_target!(|data: &[u8]| {
    if let Ok(text) = std::str::from_utf8(data) {
        fiscalclock_fuzz::check(&fiscalclock::json::infer(text));
    }
    let mut u = Unstructured::new(data);
    let year = u.int_in_range(1..=9999).unwrap_or(2024);
    let month = u.int_in_range(1..=12).unwrap_or(1);
    let day = u.int_in_range(1..=31).unwrap_or(31);
    let Some(first) = (0..=3).find_map(|n| Date::from_ymd(year, month, day - n.min(day - 1)))
    else {
        return;
    };
    let args = json!({"year_ends": dates(&mut u, first), "quarter_ends": dates(&mut u, first)});
    let out = fiscalclock::json::infer(&args.to_string());
    fiscalclock_fuzz::check(&out);
    let result: Value = serde_json::from_str(&out).unwrap();
    if let Some(candidates) = result["candidates"].as_array() {
        assert!(candidates.len() <= 57, "{args} -> {out}");
        if let Some(c) = candidates.first() {
            let valid = fiscalclock::json::validate(&c["definition"].to_string());
            assert!(valid.starts_with(r#"{"ok":true"#), "{args} -> {valid}");
        }
    }
});
