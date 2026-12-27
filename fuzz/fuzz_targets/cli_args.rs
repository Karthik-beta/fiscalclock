// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The command line of the `fiscalclock` CLI: arbitrary arguments, often made
//! of its own words, with a conformance vector's definition as the file.
#![no_main]

use libfuzzer_sys::arbitrary::Unstructured;
use libfuzzer_sys::fuzz_target;

// Operations, flags and values the parser knows, so that inputs get past the
// first word. Date ranges stay short: a 400-year export under the sanitizer
// would hit the timeout without finding anything.
const WORDS: &[&str] = &[
    "validate",
    "locate",
    "period",
    "shift",
    "parent",
    "children",
    "years",
    "format",
    "parse",
    "dimension",
    "dimension_csv",
    "overlapping",
    "to_date",
    "trailing",
    "check",
    "explain",
    "describe",
    "infer",
    "--definition",
    "def.json",
    "-",
    "--args",
    "{}",
    r#"{"date":"2024-05-01"}"#,
    r#"{"level":"year","year":2024}"#,
    r#"{"start":"2024-01-01","end_exclusive":"2024-03-01"}"#,
    r#"{"year_ends":["2024-02-03"]}"#,
    r#"{"ends":"exclusive","rows":[{"label":"FY2024","start":"2024-01-01","end":"2025-01-01"}]}"#,
    "--csv",
    "rows.csv",
    "--ends",
    "inclusive",
    "exclusive",
    "--start",
    "--end-exclusive",
    "2024-01-01",
    "2024-02-29",
    "2025-01-01",
    "--format",
    "json",
    "csv",
    "parquet",
    "sql",
    "--table",
    "fiscal_calendar",
    "--create-table",
    "--help",
    "--version",
];

// The pieces of the file rows.csv.
const CSV: &[&str] = &[
    "label",
    "level",
    "year",
    "index",
    "start",
    "end",
    ",",
    ",",
    ",",
    ",",
    "\n",
    "\n",
    "\r",
    "\"",
    "FY2024",
    "quarter",
    "2024",
    "1",
    "2024-01-01",
    "2024-12-31",
];

fuzz_target!(init: { fiscalclock_fuzz::definitions(); }, |data: &[u8]| {
    let mut u = Unstructured::new(data);
    let defs = fiscalclock_fuzz::definitions();
    let definition = defs[u.choose_index(defs.len()).unwrap_or(0)].to_string();
    let mut args = vec![String::from("fiscalclock")];
    for _ in 0..u.int_in_range(0..=12).unwrap_or(0) {
        if u.ratio(1u8, 4).unwrap_or(false) {
            args.push(u.arbitrary().unwrap_or_default());
        } else {
            args.push(WORDS[u.choose_index(WORDS.len()).unwrap_or(0)].into());
        }
    }
    let mut csv = String::new();
    for _ in 0..u.int_in_range(0..=40).unwrap_or(0) {
        if u.ratio(1u8, 8).unwrap_or(false) {
            csv.push(u.arbitrary().unwrap_or_default());
        } else {
            csv.push_str(CSV[u.choose_index(CSV.len()).unwrap_or(0)]);
        }
    }
    let out = fiscalclock_cli::run(&args, &mut |path: &str| {
        let text = if path == "rows.csv" { &csv } else { &definition };
        Ok(text.as_bytes().to_vec())
    });
    match out.code {
        0 => assert!(out.stderr.is_empty(), "stderr on success: {}", out.stderr),
        1 => {
            let text = std::str::from_utf8(&out.stdout).expect("errors are UTF-8");
            assert!(text.starts_with(r#"{"errors":"#), "exit 1 without errors: {text}");
            fiscalclock_fuzz::check(text);
        }
        2 => assert!(out.stdout.is_empty() && !out.stderr.is_empty(), "exit 2: {args:?}"),
        code => panic!("exit code {code}: {args:?}"),
    }
});
