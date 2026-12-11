// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Argument and validation edge cases that the other suites do not reach:
//! values of the wrong JSON type or out of range, and string escapes.

mod common;

use common::*;
use fiscalclock::{Date, Definition, ErrorCode, FiscalCalendar};
use serde_json::{Value, json};

/// The first error of a JSON API call, as (code, path).
fn call_error(c: &FiscalCalendar, op: &str, args: Value) -> (String, String) {
    let out: Value = serde_json::from_str(&c.call_json(op, &args.to_string())).unwrap();
    let e = &out["errors"][0];
    (
        e["code"].as_str().unwrap().into(),
        e["path"].as_str().unwrap().into(),
    )
}

fn is(code: &str, path: &str) -> (String, String) {
    (code.into(), path.into())
}

#[test]
fn json_arguments_out_of_range_or_of_the_wrong_type() {
    let c = cal(&nrf());
    // A year too large for 32 bits inside a period argument.
    let big_year = json!({"period": {"level": "year", "year": 99_999_999_999u64}, "n": 1});
    assert_eq!(
        call_error(&c, "shift", big_year),
        is("OUT_OF_RANGE", "period")
    );
    // A level that is not a string.
    let q = json!({"level": "quarter", "year": 2023, "index": 1});
    assert_eq!(
        call_error(&c, "children", json!({"period": q, "level": 3})),
        is("INVALID_ARGUMENT", "level")
    );
    // An n above i64::MAX.
    assert_eq!(
        call_error(&c, "shift", json!({"period": q, "n": u64::MAX})),
        is("OUT_OF_RANGE", "n")
    );
    // An index too large to represent.
    let args = json!({"level": "quarter", "year": 2023, "index": 4_294_967_296u64});
    assert_eq!(
        call_error(&c, "period", args),
        is("PERIOD_NOT_FOUND", "index")
    );
}

#[test]
fn labels_escape_control_characters_in_json() {
    let mut def = nrf();
    def["naming"]["schemes"]["fy"]["templates"]["year"] = json!("FY\u{8}\u{c}\r{yyyy}");
    let c = cal(&def);
    let out = c.call_json("format", r#"{"period":{"level":"year","year":2023}}"#);
    assert!(out.contains(r#""label":"FY\b\f\r2023""#), "{out}");
}

#[test]
fn dates_reject_day_zero_and_parse_with_from_str() {
    assert_eq!(Date::from_ymd(2024, 1, 0), None);
    assert!("2024-02-30".parse::<Date>().is_err());
    assert_eq!("2024-02-29".parse::<Date>().unwrap(), d("2024-02-29"));
}

#[test]
fn a_calendar_built_from_a_definition_matches_from_json() {
    let text = nrf().to_string();
    let a = FiscalCalendar::new(Definition::from_json(&text).unwrap());
    let b = FiscalCalendar::from_json(&text).unwrap();
    assert_eq!(a.calendar_id(), b.calendar_id());
    assert_eq!(
        a.locate(d("2024-02-03")).unwrap(),
        b.locate(d("2024-02-03")).unwrap()
    );
}

fn errors_of(def: &Value) -> Vec<(ErrorCode, String)> {
    Definition::from_json(&def.to_string())
        .expect_err("definition should be rejected")
        .into_vec()
        .into_iter()
        .map(|e| (e.code, e.path))
        .collect()
}

/// `edit` applied to the NRF definition gives exactly one error.
fn only(edit: impl Fn(&mut Value), code: ErrorCode, path: &str) {
    let mut def = nrf();
    edit(&mut def);
    assert_eq!(errors_of(&def), [(code, path.to_string())], "{def}");
}

#[test]
fn blocks_of_the_wrong_type() {
    use ErrorCode::*;
    only(|d| d["year"] = json!(5), InvalidType, "year");
    only(|d| d["subdivision"] = json!([]), InvalidType, "subdivision");
    only(
        |d| d["year"]["anchor"] = json!("end"),
        InvalidType,
        "year.anchor",
    );
    only(
        |d| d["year"]["anchor"]["day"] = json!(true),
        InvalidType,
        "year.anchor.day",
    );
    only(
        |d| d["year"]["anchor"]["day"] = json!(0),
        InvalidValue,
        "year.anchor.day",
    );
    only(
        |d| d["week"]["starts_on"] = json!({}),
        InvalidType,
        "week.starts_on",
    );
    only(
        |d| d["subdivision"]["quarters"] = json!(4),
        InvalidType,
        "subdivision.quarters",
    );
    only(
        |d| d["naming"]["schemes"] = json!([]),
        InvalidType,
        "naming.schemes",
    );
    only(
        |d| d["naming"]["schemes"]["fy"]["templates"] = json!({}),
        InvalidValue,
        "naming.schemes.fy.templates",
    );
    only(
        |d| d["naming"]["schemes"]["fy"]["templates"]["year"] = json!(5),
        InvalidType,
        "naming.schemes.fy.templates.year",
    );
}

#[test]
fn missing_blocks_and_fields() {
    use ErrorCode::*;
    only(
        |d| {
            d["year"].as_object_mut().unwrap().remove("type");
        },
        MissingField,
        "year.type",
    );
    only(
        |d| {
            d["year"].as_object_mut().unwrap().remove("anchor");
        },
        MissingField,
        "year.anchor",
    );
    only(
        |d| {
            d["naming"].as_object_mut().unwrap().remove("schemes");
        },
        MissingField,
        "naming.schemes",
    );
    only(
        |d| {
            d["naming"]["schemes"]["fy"]
                .as_object_mut()
                .unwrap()
                .remove("templates");
        },
        MissingField,
        "naming.schemes.fy.templates",
    );
    let mut def = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    def["year"].as_object_mut().unwrap().remove("start");
    assert_eq!(errors_of(&def), [(MissingField, "year.start".to_string())]);
    def["year"]["start"] = json!("04-01");
    assert_eq!(errors_of(&def), [(InvalidType, "year.start".to_string())]);
}

#[test]
fn table_and_era_lists_of_the_wrong_type() {
    use ErrorCode::*;
    let mut def = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    def["subdivision"] = json!({"type": "table", "boundaries": "2023-01-01", "quarters": [13]});
    assert_eq!(
        errors_of(&def),
        [(InvalidType, "subdivision.boundaries".to_string())]
    );

    let mut def = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    def["naming"]["schemes"]["fy"]["templates"]["year"] = json!("{era}{era_year}");
    def["naming"]["schemes"]["fy"]["eras"] = json!({"year_one": "Gannen", "list": "Reiwa"});
    assert_eq!(
        errors_of(&def),
        [(InvalidType, "naming.schemes.fy.eras.list".to_string())]
    );
    def["naming"]["schemes"]["fy"]["eras"]["list"] = json!(["Reiwa"]);
    assert_eq!(
        errors_of(&def),
        [(InvalidType, "naming.schemes.fy.eras.list[0]".to_string())]
    );
}
