// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! One test per rule that the spec states in prose and no conformance vector
//! pins, so that a change to the rule fails here as well as in review.

mod changes;
mod common;

use common::*;
use fiscalclock::{Date, ErrorCode, Level, json};
use serde_json::{Value, json};

fn errors(out: &str) -> Vec<(String, String)> {
    let v: Value = serde_json::from_str(out).unwrap();
    v["errors"]
        .as_array()
        .unwrap_or_else(|| panic!("expected errors, got {out}"))
        .iter()
        .map(|e| {
            (
                e["code"].as_str().unwrap().into(),
                e["path"].as_str().unwrap().into(),
            )
        })
        .collect()
}

fn validate(def: &Value) -> Vec<(String, String)> {
    errors(&json::validate(&def.to_string()))
}

fn call(def: &Value, op: &str, args: &str) -> Vec<(String, String)> {
    errors(&json::call(&def.to_string(), op, args))
}

fn one(code: &str, path: &str) -> Vec<(String, String)> {
    vec![(code.into(), path.into())]
}

#[test]
fn another_spec_version_is_the_only_error_reported() {
    let mut def = nrf();
    def["spec_version"] = json!(2);
    def["week"]["colour"] = json!("blue");
    assert_eq!(
        validate(&def),
        one("UNSUPPORTED_SPEC_VERSION", "spec_version")
    );
}

#[test]
fn null_means_absent_for_optional_fields_without_a_default() {
    let mut def = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    def["year"]["short_month"] = Value::Null;
    def["naming"]["schemes"]["fy"]["century_pivot"] = Value::Null;
    let out: Value = serde_json::from_str(&json::validate(&def.to_string())).unwrap();
    assert_eq!(out["ok"], true, "{out}");
    let canonical = out["canonical"].as_str().unwrap();
    let again: Value = serde_json::from_str(&json::validate(canonical)).unwrap();
    assert_eq!(again["calendar_id"], out["calendar_id"]);

    // `exceptions: null` is absent, and absent exceptions leave the canonical
    // form, and so the calendar_id, as they were in 0.1.0.
    let mut def = nrf();
    let plain = json::validate(&def.to_string());
    def["exceptions"] = Value::Null;
    assert_eq!(json::validate(&def.to_string()), plain);
    assert!(!plain.contains("exceptions"), "{plain}");
}

#[test]
fn offset_is_limited_to_one_billion_either_way() {
    for (offset, ok) in [
        (1_000_000_000i64, true),
        (-1_000_000_000, true),
        (1_000_000_001, false),
        (-1_000_000_001, false),
    ] {
        let mut def = nrf();
        def["naming"]["schemes"]["fy"]["offset"] = json!(offset);
        let out: Value = serde_json::from_str(&json::validate(&def.to_string())).unwrap();
        if ok {
            assert_eq!(out["ok"], true, "{offset}: {out}");
        } else {
            assert_eq!(
                validate(&def),
                one("INVALID_VALUE", "naming.schemes.fy.offset"),
                "{offset}"
            );
        }
    }
}

#[test]
fn sub_year_templates_need_their_index_placeholder() {
    for (level, template) in [
        ("quarter", "FY{yyyy}"),
        ("period", "FY{yyyy} Q"),
        ("week", "W FY{yyyy}"),
    ] {
        let mut def = nrf();
        def["naming"]["schemes"]["fy"]["templates"][level] = json!(template);
        let path = format!("naming.schemes.fy.templates.{level}");
        assert_eq!(validate(&def), one("INVALID_TEMPLATE", &path), "{level}");
    }
}

#[test]
fn parse_of_an_out_of_range_year_is_out_of_range_at_label() {
    assert_eq!(
        call(&nrf(), "parse", r#"{"label":"FY9999"}"#),
        one("OUT_OF_RANGE", "label")
    );
    assert_eq!(
        call(&nrf(), "parse", r#"{"label":"FY0000"}"#),
        one("OUT_OF_RANGE", "label")
    );
}

#[test]
fn arguments_unknown_keys_ignored_unknown_op_and_non_object_rejected() {
    let out: Value = serde_json::from_str(&json::call(
        &nrf().to_string(),
        "locate",
        r#"{"date":"2024-02-03","note":1}"#,
    ))
    .unwrap();
    assert!(out.get("errors").is_none(), "{out}");
    assert_eq!(
        call(&nrf(), "frobnicate", "{}"),
        one("INVALID_ARGUMENT", "op")
    );
    assert_eq!(call(&nrf(), "locate", "[]"), one("INVALID_ARGUMENT", ""));
}

#[test]
fn index_rules() {
    assert_eq!(
        call(
            &nrf(),
            "period",
            r#"{"level":"quarter","year":2023,"index":-1}"#
        ),
        one("PERIOD_NOT_FOUND", "index")
    );
    assert_eq!(
        call(
            &nrf(),
            "period",
            r#"{"level":"quarter","year":2023,"index":99999999999}"#
        ),
        one("PERIOD_NOT_FOUND", "index")
    );
    assert_eq!(
        call(
            &nrf(),
            "period",
            r#"{"level":"year","year":2023,"index":1}"#
        ),
        one("INVALID_ARGUMENT", "index")
    );
}

#[test]
fn a_year_beyond_i32_is_out_of_range() {
    assert_eq!(
        call(&nrf(), "period", r#"{"level":"year","year":99999999999}"#),
        one("OUT_OF_RANGE", "year")
    );
}

#[test]
fn an_unformattable_dimension_label_is_null_in_json_and_empty_in_csv() {
    let mut def = nrf();
    def["naming"]["schemes"]["fy"]["offset"] = json!(9000);
    let args = r#"{"start":"2024-02-03","end_exclusive":"2024-02-04"}"#;
    let rows: Value =
        serde_json::from_str(&json::call(&def.to_string(), "dimension", args)).unwrap();
    assert_eq!(rows[0]["fiscal_year"], 11023, "{rows}");
    assert_eq!(rows[0]["label_fy_year"], Value::Null, "{rows}");
    let csv: Value =
        serde_json::from_str(&json::call(&def.to_string(), "dimension_csv", args)).unwrap();
    let text = csv.as_str().unwrap_or_else(|| panic!("{csv}"));
    let header: Vec<&str> = text.lines().next().unwrap().split(',').collect();
    let row: Vec<&str> = text.lines().nth(1).unwrap().split(',').collect();
    let col = header.iter().position(|h| *h == "label_fy_year").unwrap();
    assert_eq!(row[col], "");
}

// ---- exceptions.history (0.2.0) ----

/// The JSON of a successful operation; fails the test on `{"errors":[...]}`.
fn success(out: &str) -> Value {
    let v: Value = serde_json::from_str(out).unwrap();
    assert!(v.get("errors").is_none(), "{out}");
    v
}

#[test]
fn canonical_form_with_exceptions() {
    let out = success(&json::validate(&changes::pg().to_string()));
    let canonical = out["canonical"].as_str().unwrap();
    assert!(
        canonical.contains(r#""exceptions":{"history":[{"from":"2025-04-01","subdivision":{"month_start_day":1,"quarters":[3,3,3,3],"type":"calendar_months"},"transition":{"start":"2024-07-01","subdivision":{"month_start_day":1,"quarters":[3,3,3],"type":"calendar_months"}},"year":{"short_month":null,"start":{"day":1,"month":4},"type":"fixed_date"}}]}"#),
        "{canonical}"
    );
    // The canonical form validates to itself.
    let again = success(&json::validate(canonical));
    assert_eq!(again["canonical"], out["canonical"]);
    assert_eq!(again["calendar_id"], out["calendar_id"]);

    // An absent transition is written as null, and null means absent.
    // Here only the quarters change, from three to four months long.
    let mut def = changes::fixed(4, "start", "FY{yyyy}");
    def["exceptions"] = json!({"history": [{
        "year": {"type": "fixed_date", "start": {"month": 4, "day": 1}},
        "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [4, 4, 4]},
        "from": "2025-04-01"
    }]});
    let absent = success(&json::validate(&def.to_string()));
    assert!(
        absent["canonical"]
            .as_str()
            .unwrap()
            .contains(r#""transition":null"#)
    );
    def["exceptions"]["history"][0]["transition"] = Value::Null;
    assert_eq!(success(&json::validate(&def.to_string())), absent);

    // The transition is part of the identity.
    let mut other = changes::pg();
    other["exceptions"]["history"][0]["transition"]["subdivision"]["quarters"] = json!([4, 5]);
    assert_ne!(
        success(&json::validate(&other.to_string()))["calendar_id"],
        out["calendar_id"]
    );
}

#[test]
fn weeks_follow_one_rule_in_a_calendar_months_transition() {
    // The spec's P&G example: 1 July 2024 is a Monday, so the transition has
    // 39 seven-day weeks and week 40 is Monday 31 March 2025 alone.
    let def = changes::pg().to_string();
    let weeks = success(&json::call(
        &def,
        "children",
        r#"{"period":{"level":"year","year":2024},"level":"week"}"#,
    ));
    let weeks = weeks.as_array().unwrap();
    assert_eq!(weeks.len(), 40);
    assert!(weeks[..39].iter().all(|w| w["days"] == 7));
    assert_eq!(
        (weeks[0]["start"].as_str(), weeks[0]["last_day"].as_str()),
        (Some("2024-07-01"), Some("2024-07-07"))
    );
    assert_eq!(
        (weeks[39]["start"].as_str(), weeks[39]["days"].as_i64()),
        (Some("2025-03-31"), Some(1))
    );
    assert!(
        weeks
            .iter()
            .all(|w| w["weeks"].is_null() && w["has_extra_week"] == false)
    );
    // The following year starts on a Tuesday, so its week 1 has six days.
    let w1 = success(&json::call(
        &def,
        "period",
        r#"{"level":"week","year":2025,"index":1}"#,
    ));
    assert_eq!(
        (w1["start"].as_str(), w1["days"].as_i64()),
        (Some("2025-04-01"), Some(6))
    );
}

#[test]
fn weeks_nest_only_in_week_pattern_years() {
    // A calendar_months transition: a week's parent is the year, and the
    // weeks of a quarter are not nested.
    let pg = changes::pg();
    let week = r#"{"period":{"level":"week","year":2024,"index":3}}"#;
    let parent = success(&json::call(&pg.to_string(), "parent", week));
    assert_eq!(
        (parent["level"].as_str(), parent["year"].as_i64()),
        (Some("year"), Some(2024))
    );
    assert_eq!(
        call(
            &pg,
            "children",
            r#"{"period":{"level":"quarter","year":2024,"index":1},"level":"week"}"#
        ),
        one("LEVEL_NOT_NESTED", "level")
    );

    // A week_pattern transition: a week's parent is its period, and quarters
    // and periods have weeks.
    let retail = changes::retail_to_september();
    let week = r#"{"period":{"level":"week","year":2024,"index":5}}"#;
    let parent = success(&json::call(&retail.to_string(), "parent", week));
    assert_eq!(
        (parent["level"].as_str(), parent["index"].as_i64()),
        (Some("period"), Some(2))
    );
    let weeks = success(&json::call(
        &retail.to_string(),
        "children",
        r#"{"period":{"level":"quarter","year":2024,"index":3},"level":"week"}"#,
    ));
    let numbers: Vec<_> = weeks
        .as_array()
        .unwrap()
        .iter()
        .map(|w| w["index"].as_i64().unwrap())
        .collect();
    assert_eq!(numbers, (27..=34).collect::<Vec<_>>());
}

#[test]
fn explain_names_the_history_entry_it_applies() {
    // The wording is not API; only the field path it names is checked.
    let def = changes::siemens().to_string();
    let rule = |date: &str| -> String {
        let e = success(&json::call(
            &def,
            "explain",
            &format!(r#"{{"date":"{date}"}}"#),
        ));
        e["steps"][0]["rule"].as_str().unwrap().to_string()
    };
    assert!(!rule("2024-09-30").contains("exceptions.history[0]"));
    assert!(rule("2025-06-15").contains("exceptions.history[0].transition"));
    let regime = rule("2026-04-01");
    assert!(regime.contains("exceptions.history[0]") && !regime.contains(".transition"));
}

/// Two listed years of 420 days, longer than any rule-based year, each in
/// four table periods of 100, 100, 100 and 120 days.
fn long_table_years() -> Value {
    let first = Date::from_ymd(2020, 1, 1).unwrap();
    let iso = |days: i64| first.checked_add_days(days).unwrap().to_string();
    let years: Vec<String> = [0, 420, 840].into_iter().map(iso).collect();
    let mut periods = Vec::new();
    for y in [0, 420] {
        periods.extend([0, 100, 200, 300].into_iter().map(|c| iso(y + c)));
    }
    periods.push(iso(840));
    json!({
        "spec_version": 1,
        "year": {"type": "table", "boundaries": years},
        "week": {"starts_on": "monday", "numbering": "contains_start"},
        "subdivision": {"type": "table", "boundaries": periods, "quarters": [1, 1, 1, 1]},
        "naming": naming("start"),
    })
}

/// `shift` reaches every period of the supported range: from the first
/// period at each level to the last and back, and one step further is
/// `OUT_OF_RANGE` (spec/api-v1.md, shift).
#[test]
fn shift_spans_the_whole_supported_range() {
    for def in [
        nrf(),
        fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start"),
        long_table_years(),
    ] {
        let c = cal(&def);
        let years: Vec<_> = (1..=10_000)
            .filter_map(|n| c.period(Level::Year, n, None).ok())
            .collect();
        for level in [Level::Quarter, Level::Period, Level::Week] {
            let all: Vec<_> = years
                .iter()
                .flat_map(|y| c.children(y, level).unwrap())
                .collect();
            let (first, last) = (&all[0], &all[all.len() - 1]);
            let steps = all.len() as i64 - 1;
            assert_eq!(&c.shift(first, steps).unwrap(), last, "{level:?} {def}");
            assert_eq!(&c.shift(last, -steps).unwrap(), first, "{level:?} {def}");
            let past = c.shift(first, steps + 1).unwrap_err();
            assert_eq!(past.code, ErrorCode::OutOfRange, "{level:?} {def}");
        }
    }
}

/// A stub year whose anchor falls in the next calendar year (ADR-0024):
/// period 1 of the year from 2024-11-01 ends on the Saturday nearest
/// the last day of January 2025, a Friday, so on 2025-02-01, and period 2
/// starts the next day.
#[test]
fn a_stub_anchor_can_fall_in_the_next_calendar_year() {
    let mut def = fixed_date(11, 1, None, "sunday", &[3, 3, 3, 3], "start");
    def["subdivision"] = json!({
        "type": "week_pattern",
        "periods": [13, 13, 13, 13],
        "quarters": [1, 1, 1, 1],
        "stub": {"anchor": {"month": 1, "day": "last", "rule": "nearest"}, "absorb": "first_and_last"}
    });
    let p = cal(&def).period(Level::Period, 2024, Some(2)).unwrap();
    assert_eq!(p.start, d("2025-02-02"));
}

/// spec/api-v1.md, years: at most 10,000 years, `to` − `from` + 1 ≤ 10,000.
/// A span of exactly 10,000 passes that check and fails only on the range.
#[test]
fn years_accepts_exactly_ten_thousand_years() {
    let range = |from: i64, to: i64| {
        call(
            &nrf(),
            "years",
            &json!({"from": from, "to": to}).to_string(),
        )
    };
    assert_ne!(range(0, 9999), one("INVALID_ARGUMENT", "to"));
    assert_eq!(range(0, 10_000), one("INVALID_ARGUMENT", "to"));
}

/// spec/api-v1.md, dimension: an empty range returns [] without the range
/// check, even where no fiscal year exists.
#[test]
fn an_empty_dimension_range_skips_the_range_check() {
    for date in ["0001-01-01", "9999-12-31"] {
        let out = json::call(
            &nrf().to_string(),
            "dimension",
            &json!({"start": date, "end_exclusive": date}).to_string(),
        );
        assert_eq!(out, "[]", "{date}");
    }
}

/// An era year names a year number only if that era labels it: with 令和
/// from fiscal year 2019, 平成31年度 names no fiscal year, and 令和元年度 names
/// the year from 2019-04-01 (conformance/vectors/cited/japan-era-fiscal-years.json).
#[test]
fn an_era_label_must_name_a_year_its_era_labels() {
    let mut def = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    def["naming"]["schemes"]["fy"]["templates"] = json!({"year": "{era}{era_year}年度"});
    def["naming"]["schemes"]["fy"]["eras"] = json!({"year_one": "元", "list": [
        {"name": "平成", "year_one": 1989, "first_year": 1989},
        {"name": "令和", "year_one": 2019, "first_year": 2019}
    ]});
    let c = cal(&def);
    assert_eq!(c.parse("令和元年度").unwrap().start, d("2019-04-01"));
    assert_eq!(c.parse("平成30年度").unwrap().start, d("2018-04-01"));
    assert_eq!(
        c.parse("平成31年度").unwrap_err().code,
        ErrorCode::LabelNotRecognised
    );
    // With {yyyy} beside them, the two must name the same year number.
    def["naming"]["schemes"]["fy"]["templates"] = json!({"year": "{era}{era_year}年度 ({yyyy})"});
    let c = cal(&def);
    assert_eq!(c.parse("令和元年度 (2019)").unwrap().start, d("2019-04-01"));
    assert_eq!(
        c.parse("令和元年度 (2020)").unwrap_err().code,
        ErrorCode::LabelNotRecognised
    );
}
