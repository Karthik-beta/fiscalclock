// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The CLI against the conformance vectors: its JSON is the core's, byte for
//! byte, its CSV is `dimension_csv`'s, and its exit codes follow ADR-0044.
//! `load_check.py` loads the SQL and Parquet output into real engines.

use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use fiscalclock::{Date, FiscalCalendar, json};
use fiscalclock_cli::{Output, run};
use serde_json::Value;

fn vectors() -> Vec<(PathBuf, Value)> {
    fn walk(dir: &Path, out: &mut Vec<(PathBuf, Value)>) {
        for entry in std::fs::read_dir(dir).unwrap() {
            let path = entry.unwrap().path();
            if path.is_dir() {
                walk(&path, out);
            } else if path.extension().is_some_and(|e| e == "json") {
                let v: Value =
                    serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
                out.push((path, v));
            }
        }
    }
    let mut out = Vec::new();
    walk(
        &Path::new(env!("CARGO_MANIFEST_DIR")).join("../conformance/vectors"),
        &mut out,
    );
    out.sort_by(|a, b| a.0.cmp(&b.0));
    assert!(out.len() > 50, "found only {} vectors", out.len());
    out
}

/// Runs the CLI in-process with `definition` as the file `def.json`.
fn cli(definition: &str, args: &[&str]) -> Output {
    let mut read = |path: &str| {
        assert_eq!(path, "def.json");
        Ok(definition.as_bytes().to_vec())
    };
    run(["fiscalclock"].iter().chain(args), &mut read)
}

fn text(out: &Output) -> &str {
    std::str::from_utf8(&out.stdout).unwrap()
}

#[test]
fn every_vector_case_prints_the_core_json() {
    let mut cases = 0;
    for (path, v) in vectors() {
        let definition = v["definition"].to_string();
        for case in v["cases"].as_array().unwrap() {
            let op = case["op"].as_str().unwrap();
            let args = case["args"].to_string();
            let want = if op == "validate" {
                json::validate(&definition)
            } else if op == "infer" {
                json::infer(&args)
            } else {
                json::call(&definition, op, &args)
            };
            let mut words = vec![op, "--args", &args];
            if op != "infer" {
                words.extend(["--definition", "def.json"]);
            }
            let out = cli(&definition, &words);
            assert_eq!(text(&out), want, "{} {op} {args}", path.display());
            assert_eq!(
                out.code,
                if want.starts_with("{\"errors\":") {
                    1
                } else {
                    0
                },
                "{}",
                path.display()
            );
            if let Some(expect) = case.get("expect") {
                assert_eq!(
                    &serde_json::from_str::<Value>(&want).unwrap(),
                    expect,
                    "{} {op}",
                    path.display()
                );
            }
            cases += 1;
        }
    }
    assert!(cases > 1000, "ran only {cases} cases");
}

#[test]
fn every_dimension_case_exports_in_every_format() {
    let mut cases = 0;
    for (path, v) in vectors() {
        let definition = v["definition"].to_string();
        for case in v["cases"]
            .as_array()
            .unwrap()
            .iter()
            .filter(|c| c["op"] == "dimension")
        {
            let args = case["args"].to_string();
            let csv = cli(
                &definition,
                &[
                    "dimension",
                    "--definition",
                    "def.json",
                    "--args",
                    &args,
                    "--format",
                    "csv",
                ],
            );
            let core = json::call(&definition, "dimension_csv", &args);
            if core.starts_with("{\"errors\":") {
                assert_eq!(
                    (csv.code, text(&csv)),
                    (1, core.as_str()),
                    "{}",
                    path.display()
                );
                continue;
            }
            let want: String = serde_json::from_str(&core).unwrap();
            assert_eq!(
                (csv.code, text(&csv)),
                (0, want.as_str()),
                "{}",
                path.display()
            );
            for format in ["sql", "parquet"] {
                let out = cli(
                    &definition,
                    &[
                        "dimension",
                        "--definition",
                        "def.json",
                        "--args",
                        &args,
                        "--format",
                        format,
                    ],
                );
                assert_eq!(
                    (out.code, out.stderr.as_str()),
                    (0, ""),
                    "{} {format}",
                    path.display()
                );
            }
            cases += 1;
        }
    }
    assert!(cases > 20, "ran only {cases} dimension cases");
}

/// Gate E item 3: the CSV export equals `dimension_csv` byte for byte for the
/// NRF, Apple and Vishay vectors, over every fiscal year the vector names.
#[test]
fn csv_equals_dimension_csv_for_nrf_apple_and_vishay() {
    for name in [
        "nrf-53-week-years",
        "apple-10q-2023-12-30",
        "vishay-10q-quarter-ends",
    ] {
        let (_, v) = vectors()
            .into_iter()
            .find(|(p, _)| p.file_stem().unwrap() == name)
            .unwrap();
        let definition = v["definition"].to_string();
        let years: Vec<i64> = v["cases"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|c| c["args"]["year"].as_i64())
            .collect();
        let bound = |year: i64, key: &str| {
            let p: Value = serde_json::from_str(&json::call(
                &definition,
                "period",
                &format!(r#"{{"level":"year","year":{year}}}"#),
            ))
            .unwrap();
            Date::parse_iso(p[key].as_str().unwrap()).unwrap()
        };
        let start = bound(*years.iter().min().unwrap(), "start");
        let end = bound(*years.iter().max().unwrap(), "end_exclusive");
        let want = FiscalCalendar::from_json(&definition)
            .unwrap()
            .dimension_csv(start, end)
            .unwrap();
        let (s, e) = (start.to_string(), end.to_string());
        let args = [
            "dimension",
            "--definition",
            "def.json",
            "--start",
            &s,
            "--end-exclusive",
            &e,
            "--format",
            "csv",
        ];
        let out = cli(&definition, &args);
        assert_eq!(out.code, 0, "{name}");
        assert!(
            out.stdout == want.as_bytes(),
            "{name}: the CSV differs from dimension_csv"
        );
        assert!(
            want.lines().count() > 360,
            "{name}: only {} lines",
            want.lines().count()
        );
    }
}

const DEFINITION: &str = r#"{"spec_version":1,
  "year":{"type":"fixed_date","start":{"month":4,"day":1}},
  "week":{"starts_on":"monday","numbering":"contains_start"},
  "subdivision":{"type":"calendar_months","month_start_day":1,"quarters":[3,3,3,3]},
  "naming":{"default":"fy","schemes":{"fy":{"year_number":"end","century_pivot":2069,"templates":{"year":"FY'{yy}","quarter":"Q{q} FY'{yy}"}}}}}"#;

#[test]
fn sql_doubles_quotes_and_quotes_column_names() {
    let args = [
        "dimension",
        "--definition",
        "def.json",
        "--start",
        "2025-04-01",
        "--end-exclusive",
        "2025-04-02",
    ];
    let out = cli(
        DEFINITION,
        &[
            &args[..],
            &["--format", "sql", "--table", "t", "--create-table"],
        ]
        .concat(),
    );
    assert_eq!(out.code, 0, "{}", out.stderr);
    let sql = text(&out);
    assert!(
        sql.starts_with("CREATE TABLE \"t\" (\n  \"date\" DATE,\n  \"calendar_id\" VARCHAR,\n"),
        "{sql}"
    );
    assert!(sql.contains("'FY''26', 'Q1 FY''26');\n"), "{sql}");
    assert_eq!(sql.matches("INSERT INTO \"t\" (").count(), 1);
    let without = cli(DEFINITION, &[&args[..], &["--format", "sql"]].concat());
    assert!(text(&without).starts_with("INSERT INTO \"fiscal_calendar\" ("));
}

#[test]
fn sql_refuses_a_backslash_in_a_label() {
    let definition = DEFINITION.replace(r#""Q{q} FY'{yy}""#, r#""Q{q} FY'{yy}\\""#);
    let args = [
        "dimension",
        "--definition",
        "def.json",
        "--start",
        "2025-04-01",
        "--end-exclusive",
        "2025-04-02",
    ];
    let sql = cli(&definition, &[&args[..], &["--format", "sql"]].concat());
    assert_eq!(sql.code, 2);
    assert!(sql.stdout.is_empty());
    assert!(
        sql.stderr
            .starts_with("error: column label_fy_quarter has a backslash"),
        "{}",
        sql.stderr
    );
    // The other formats keep the label as it is.
    let csv = cli(&definition, &[&args[..], &["--format", "csv"]].concat());
    assert_eq!(csv.code, 0);
    assert!(text(&csv).ends_with(",Q1 FY'26\\\n"), "{}", text(&csv));
}

#[test]
fn empty_range_exports_header_only() {
    let args = [
        "dimension",
        "--definition",
        "def.json",
        "--start",
        "2025-04-01",
        "--end-exclusive",
        "2025-04-01",
    ];
    let sql = cli(DEFINITION, &[&args[..], &["--format", "sql"]].concat());
    assert_eq!((sql.code, text(&sql)), (0, ""));
    let parquet = cli(DEFINITION, &[&args[..], &["--format", "parquet"]].concat());
    assert_eq!(parquet.code, 0);
    assert!(parquet.stdout.starts_with(b"PAR1") && parquet.stdout.ends_with(b"PAR1"));
}

#[test]
fn exit_codes() {
    let usage = |args: &[&str]| {
        let out = cli(DEFINITION, args);
        assert_eq!(out.code, 2, "{args:?}");
        assert!(out.stdout.is_empty() && !out.stderr.is_empty(), "{args:?}");
    };
    usage(&[]);
    usage(&["nope", "--definition", "def.json"]);
    usage(&["locate"]);
    usage(&[
        "locate",
        "--definition",
        "def.json",
        "--start",
        "2025-04-01",
    ]);
    usage(&[
        "dimension",
        "--definition",
        "def.json",
        "--args",
        "{}",
        "--start",
        "2025-04-01",
    ]);
    usage(&["dimension", "--definition", "def.json", "--format", "xlsx"]);
    usage(&[
        "dimension",
        "--definition",
        "def.json",
        "--format",
        "sql",
        "--table",
        "a;b",
    ]);

    usage(&["check", "--definition", "def.json", "--csv", "def.json"]);
    usage(&["check", "--definition", "def.json", "--ends", "inclusive"]);

    let missing = run(
        ["fiscalclock", "validate", "--definition", "nowhere.json"],
        &mut |_: &str| Err(std::io::Error::from(std::io::ErrorKind::NotFound)),
    );
    assert_eq!(missing.code, 2);
    let binary = run(
        ["fiscalclock", "validate", "--definition", "x"],
        &mut |_: &str| Ok(vec![0xff]),
    );
    assert_eq!(binary.code, 2);

    // Errors from the operation: their JSON on stdout, exit 1.
    let bad = cli(
        "{}",
        &[
            "dimension",
            "--definition",
            "def.json",
            "--format",
            "parquet",
        ],
    );
    assert_eq!(bad.code, 1);
    assert!(text(&bad).starts_with("{\"errors\":[{\"code\":"));
    let no_args = cli(
        DEFINITION,
        &["dimension", "--definition", "def.json", "--format", "csv"],
    );
    assert_eq!(no_args.code, 1, "{}", text(&no_args));
    let bad_args = cli(
        DEFINITION,
        &["locate", "--definition", "def.json", "--args", "[1]"],
    );
    assert_eq!(bad_args.code, 1);

    for help in [&["--help"][..], &["--version"], &["dimension", "--help"]] {
        let out = cli(DEFINITION, help);
        assert_eq!(out.code, 0, "{help:?}");
        assert!(!out.stdout.is_empty() && out.stderr.is_empty());
    }
    let version = cli(DEFINITION, &["--version"]);
    assert_eq!(
        text(&version),
        format!("fiscalclock {}\n", env!("CARGO_PKG_VERSION"))
    );
}

#[test]
fn check_reads_a_csv_file() {
    let check = |definition: &'static str, csv: &'static str, text: &'static str| {
        run(
            [
                "fiscalclock",
                "check",
                "--definition",
                definition,
                "--csv",
                csv,
                "--ends",
                "inclusive",
            ],
            &mut |path: &str| {
                let text = if path == definition { DEFINITION } else { text };
                Ok(text.as_bytes().to_vec())
            },
        )
    };
    let table = "revenue,label,level,year,index,start,end\r\n\
                 \"1,000\",FY'26,,,,2025-04-01,2026-03-31\r\n\
                 2,,quarter,2026,1,2025-04-01,2025-06-29\r\n";
    let args = r#"{"ends":"inclusive","rows":[{"label":"FY'26","start":"2025-04-01","end":"2026-03-31"},{"level":"quarter","year":2026,"index":1,"start":"2025-04-01","end":"2025-06-29"}]}"#;
    let out = check("def.json", "rows.csv", table);
    assert_eq!(text(&out), json::call(DEFINITION, "check", args));
    assert!(
        text(&out).ends_with(r#""counts":{"match":1,"mismatch":1,"unknown":0,"ambiguous":0}}"#)
    );
    // Rows that do not match are a result, not a failure of the operation.
    assert_eq!((out.code, out.stderr.as_str()), (0, ""));

    let out = check("def.json", "-", "label,start,end\nFY'26,2025-04-01,\n");
    assert_eq!(out.code, 1);
    assert!(text(&out).contains(r#""code":"INVALID_ARGUMENT","path":"rows[0].end""#));
    for (definition, csv, table) in [("def.json", "rows.csv", ""), ("-", "-", "start,end\n")] {
        let out = check(definition, csv, table);
        assert_eq!((out.code, out.stdout.len()), (2, 0));
        assert!(out.stderr.starts_with("error: "), "{}", out.stderr);
    }
}

/// The binary itself, reading the definition from standard input.
#[test]
fn binary_reads_standard_input() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_fiscalclock"))
        .args([
            "locate",
            "--definition",
            "-",
            "--args",
            r#"{"date":"2025-04-01"}"#,
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    std::io::Write::write_all(&mut child.stdin.take().unwrap(), DEFINITION.as_bytes()).unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    let want = json::call(DEFINITION, "locate", r#"{"date":"2025-04-01"}"#);
    assert_eq!(String::from_utf8(out.stdout).unwrap(), want);

    let failed = Command::new(env!("CARGO_BIN_EXE_fiscalclock"))
        .args(["validate", "--definition", "nowhere.json"])
        .output()
        .unwrap();
    assert_eq!(failed.status.code(), Some(2));
}
