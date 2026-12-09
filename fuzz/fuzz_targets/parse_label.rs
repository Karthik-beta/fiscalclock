// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `parse` and `format` with arbitrary templates and labels, on the year and
//! subdivision of a conformance vector's definition.
#![no_main]

use libfuzzer_sys::arbitrary::Unstructured;
use libfuzzer_sys::fuzz_target;
use serde_json::{Value, json};

// Reading the vectors takes seconds in an instrumented build; outside the timed run.
fuzz_target!(init: { fiscalclock_fuzz::definitions(); }, |data: &[u8]| {
    let mut u = Unstructured::new(data);
    let defs = fiscalclock_fuzz::definitions();
    let mut def = defs[u.choose_index(defs.len()).unwrap_or(0)].clone();
    let mut templates = serde_json::Map::new();
    for level in ["year", "quarter", "period", "week"] {
        if u.ratio(3u8, 4).unwrap_or(true) {
            let t: String = u.arbitrary().unwrap_or_default();
            templates.insert(level.into(), Value::from(t));
        }
    }
    let pivot: Option<u16> = u.arbitrary().unwrap_or(None);
    let mut scheme = json!({"year_number": "start", "century_pivot": pivot, "templates": templates});
    // Half the inputs get an era table (ADR-0037), and then often a year
    // template that uses it, so that the era paths of parse and format run.
    if u.arbitrary().unwrap_or(false) {
        let count = u.int_in_range(1..=3).unwrap_or(1);
        let list: Vec<Value> = (0..count)
            .map(|_| {
                let name: String = u.arbitrary().unwrap_or_default();
                let one: i64 = u.int_in_range(-2..=10_001).unwrap_or(2019);
                let first: i64 = u.int_in_range(-2..=10_001).unwrap_or(2019);
                json!({"name": name, "year_one": one, "first_year": first})
            })
            .collect();
        let year_one: String = u.arbitrary().unwrap_or_default();
        scheme["eras"] = json!({"year_one": year_one, "list": list});
        if u.arbitrary().unwrap_or(false) {
            let (a, b): (String, String) = u.arbitrary().unwrap_or_default();
            scheme["templates"]["year"] = Value::from(format!("{a}{{era}}{{era_year}}{b}"));
        }
    }
    def["naming"] = json!({"default": "s", "schemes": {"s": scheme}});
    let text = def.to_string();
    let out = fiscalclock::json::validate(&text);
    fiscalclock_fuzz::check(&out);
    if out.starts_with(r#"{"ok":true"#) {
        fiscalclock_fuzz::exercise(&text, &mut u);
    }
});
