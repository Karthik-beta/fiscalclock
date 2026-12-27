// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `describe` on definitions made by changing a few fields of a conformance
//! vector's definition.
#![no_main]

use libfuzzer_sys::arbitrary::Unstructured;
use libfuzzer_sys::fuzz_target;

// Reading the vectors takes seconds in an instrumented build; outside the timed run.
fuzz_target!(init: { fiscalclock_fuzz::definitions(); }, |data: &[u8]| {
    let mut u = Unstructured::new(data);
    let defs = fiscalclock_fuzz::definitions();
    let mut def = defs[u.choose_index(defs.len()).unwrap_or(0)].clone();
    for _ in 0..u.int_in_range(0..=4u8).unwrap_or(0) {
        fiscalclock_fuzz::mutate(&mut def, &mut u);
    }
    let out = fiscalclock::json::call(&def.to_string(), "describe", "{}");
    fiscalclock_fuzz::check(&out);
    assert!(
        out.starts_with(r#"{"errors":"#) || out.contains(r#""description":""#),
        "{out}"
    );
});
