// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Times the JSON API calls that every binding makes and prints a Markdown table.
//!
//! It exits 0 unless a call fails; scripts/check_bench.py compares two builds.
//! Run with `cargo run --release -p fiscalclock-bench`.

#![forbid(unsafe_code)]

use std::hint::black_box;
use std::time::{Duration, Instant};

use fiscalclock::FiscalCalendar;

/// The definitions timed: illustrative examples from docs/examples.
const DEFINITIONS: [(&str, &str); 2] = [
    (
        "retail-4-5-4",
        include_str!("../../docs/examples/retail-4-5-4.json"),
    ),
    (
        "april-march",
        include_str!("../../docs/examples/april-march.json"),
    ),
];

/// Operation, its arguments, and a short description for the table.
const CASES: [(&str, &str, &str); 6] = [
    ("locate", r#"{"date":"2026-12-12"}"#, "one date"),
    (
        "period",
        r#"{"level":"period","year":2026,"index":7}"#,
        "one period",
    ),
    (
        "dimension",
        r#"{"start":"2020-01-01","end_exclusive":"2030-01-01"}"#,
        "10 years of daily rows",
    ),
    (
        "overlapping",
        r#"{"level":"week","start":"2020-01-01","end_exclusive":"2030-01-01"}"#,
        "weeks in 10 years",
    ),
    (
        "to_date",
        r#"{"level":"quarter","date":"2026-12-12"}"#,
        "quarter to date",
    ),
    (
        "trailing",
        r#"{"level":"period","date":"2026-12-12","n":12}"#,
        "last 12 periods",
    ),
];

const SAMPLES: usize = 11;
const SAMPLE_TIME: Duration = Duration::from_millis(200);

fn main() {
    println!("| Definition | Operation | Input | Median time per call |");
    println!("| --- | --- | --- | ---: |");
    for (name, definition) in DEFINITIONS {
        let cal = FiscalCalendar::from_json(definition)
            .unwrap_or_else(|e| panic!("{name} is not a valid definition: {e:?}"));
        for (op, args, input) in CASES {
            let out = cal.call_json(op, args);
            assert!(!out.starts_with("{\"errors\""), "{name} {op} failed: {out}");
            println!(
                "| {name} | `{op}` | {input} | {} |",
                show(median(&cal, op, args))
            );
        }
    }
}

/// The median over SAMPLES samples of the mean time per call; each sample
/// repeats the call until it has run for at least SAMPLE_TIME.
fn median(cal: &FiscalCalendar, op: &str, args: &str) -> Duration {
    let mut samples: Vec<Duration> = (0..SAMPLES)
        .map(|_| {
            let started = Instant::now();
            let mut calls = 0u32;
            while started.elapsed() < SAMPLE_TIME {
                black_box(cal.call_json(black_box(op), black_box(args)));
                calls += 1;
            }
            started.elapsed() / calls
        })
        .collect();
    samples.sort();
    samples[SAMPLES / 2]
}

fn show(d: Duration) -> String {
    let ns = d.as_nanos();
    match ns {
        0..1_000 => format!("{ns} ns"),
        1_000..1_000_000 => format!("{:.1} µs", ns as f64 / 1e3),
        _ => format!("{:.2} ms", ns as f64 / 1e6),
    }
}
