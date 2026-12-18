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

/// A 1 January calendar with `n` schemes whose year label is `template`.
fn labelled(n: usize, template: &str, era: &str) -> Value {
    let scheme = json!({
        "year_number": "start",
        "templates": {"year": template},
        "eras": {"year_one": "1", "list": [{"name": era, "year_one": 1, "first_year": 1}]},
    });
    let mut d = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    let schemes: serde_json::Map<_, _> = (0..n)
        .map(|i| (format!("s{i:02}"), scheme.clone()))
        .collect();
    d["naming"] = json!({"default": "s00", "schemes": schemes});
    d
}

#[test]
fn label_text_limits_count_characters_and_accept_the_limit() {
    // 256 characters, and more than 256 bytes.
    let template = format!("{{yyyy}}{}", "令".repeat(250));
    let d = labelled(32, &template, &"元".repeat(256));
    assert!(FiscalCalendar::from_json(&d.to_string()).is_ok());
    for (d, path) in [
        (labelled(33, "{yyyy}", "e"), "naming.schemes"),
        (
            labelled(1, &format!("{template}x"), "e"),
            "naming.schemes.s00.templates.year",
        ),
        (
            labelled(1, "{yyyy}", &"元".repeat(257)),
            "naming.schemes.s00.eras.list[0].name",
        ),
    ] {
        let errors = Definition::from_json(&d.to_string())
            .unwrap_err()
            .into_vec();
        assert_eq!(errors.len(), 1, "{errors:?}");
        assert_eq!(errors[0].code, ErrorCode::InvalidValue);
        assert_eq!(errors[0].path, path);
    }
}

#[test]
fn a_dimension_writes_at_most_128_mib_of_label_text() {
    // One day: 32 names "label_sNN_year" of 14 bytes, and 32 labels of the 4
    // digits of the era year, 32 era names of 255 bytes and 14 more bytes.
    // That is 32 * 8,192 bytes, so 512 days are exactly 128 MiB.
    let c = cal(&labelled(
        32,
        &format!("{{era_year}}{}{}", "{era}".repeat(32), "x".repeat(14)),
        &"e".repeat(255),
    ));
    let per_day = 32 * (14 + 4 + 32 * 255 + 14);
    let fits = 512;
    assert_eq!(fits * per_day, 128 * 1024 * 1024);
    let start = d("2024-01-01");
    let end = |days: usize| start.checked_add_days(days as i64).unwrap();
    assert_eq!(c.dimension(start, end(fits)).unwrap().len(), fits);
    let e = c.dimension(start, end(fits + 1)).unwrap_err();
    assert_eq!(
        (e.code, e.path.as_str()),
        (ErrorCode::InvalidArgument, "end_exclusive")
    );
}

#[test]
fn errors_in_a_scheme_do_not_repeat_a_long_name() {
    let mut d = nrf();
    let name = "s".repeat(5_000);
    let body: serde_json::Map<_, _> = (0..1_000).map(|i| (format!("u{i}"), json!(0))).collect();
    d["naming"]["schemes"][&name] = Value::Object(body);
    let out = fiscalclock::json::validate(&d.to_string());
    assert!(out.len() < 4 * name.len(), "{} bytes", out.len());
    // A name of 32 bytes is allowed, so its scheme is read.
    let mut d = nrf();
    let name = "s".repeat(32);
    d["naming"]["schemes"][&name] = json!({"colour": "red"});
    let out = fiscalclock::json::validate(&d.to_string());
    assert!(
        out.contains(&format!("naming.schemes.{name}.colour")),
        "{out}"
    );
}
