// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
mod changes;
mod common;

use common::*;
use fiscalclock::{Definition, Details, ErrorCode, FiscalCalendar, json};
use serde_json::{Value, json};

fn errors_of(def: &Value) -> Vec<(ErrorCode, String)> {
    errors_of_text(&def.to_string())
}

fn errors_of_text(text: &str) -> Vec<(ErrorCode, String)> {
    Definition::from_json(text)
        .expect_err("definition should be rejected")
        .into_vec()
        .into_iter()
        .map(|e| (e.code, e.path))
        .collect()
}

fn only(def: &Value, code: ErrorCode, path: &str) {
    assert_eq!(errors_of(def), [(code, path.to_string())], "{def}");
}

#[test]
fn invalid_json() {
    for text in ["{", "[1, 2]", "\"x\"", "", "null"] {
        assert_eq!(
            errors_of_text(text),
            [(ErrorCode::InvalidJson, String::new())],
            "{text}"
        );
    }
}

#[test]
fn unknown_field_at_every_level() {
    let mut d = nrf();
    d["colour"] = json!("red");
    only(&d, ErrorCode::UnknownField, "colour");
    let mut d = nrf();
    d["year"]["anchor"]["weekday"] = json!("saturday");
    only(&d, ErrorCode::UnknownField, "year.anchor.weekday");
    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["templates"]["day"] = json!("D{yyyy}");
    only(
        &d,
        ErrorCode::UnknownField,
        "naming.schemes.fy.templates.day",
    );
}

#[test]
fn missing_field() {
    let mut d = nrf();
    d["week"].as_object_mut().unwrap().remove("numbering");
    only(&d, ErrorCode::MissingField, "week.numbering");
    let mut d = nrf();
    d.as_object_mut().unwrap().remove("naming");
    only(&d, ErrorCode::MissingField, "naming");
}

#[test]
fn invalid_type() {
    let mut d = nrf();
    d["spec_version"] = json!("1");
    only(&d, ErrorCode::InvalidType, "spec_version");
    let mut d = nrf();
    d["year"]["anchor"]["month"] = json!(1.5);
    only(&d, ErrorCode::InvalidType, "year.anchor.month");
    let mut d = nrf();
    d["subdivision"]["periods"][3] = json!("4");
    only(&d, ErrorCode::InvalidType, "subdivision.periods[3]");
}

#[test]
fn invalid_value() {
    let cases: Vec<(Value, &str)> = vec![
        (
            {
                let mut d = nrf();
                d["year"]["anchor"]["day"] = json!(29);
                d
            },
            "year.anchor.day",
        ),
        (
            {
                let mut d = nrf();
                d["year"]["anchor"]["month"] = json!(13);
                d
            },
            "year.anchor.month",
        ),
        (
            {
                let mut d = nrf();
                d["week"]["starts_on"] = json!("Sunday");
                d
            },
            "week.starts_on",
        ),
        (
            {
                let mut d = nrf();
                d["subdivision"]["periods"] = json!(vec![4; 11]);
                d
            },
            "subdivision.periods",
        ),
        (
            {
                let mut d = nrf();
                d["subdivision"]["periods"][0] = json!(0);
                d
            },
            "subdivision.periods[0]",
        ),
        (
            {
                let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
                d["year"]["short_month"] = json!("clamp");
                d
            },
            "year.short_month",
        ),
        (
            {
                let mut d = nrf();
                d["naming"]["schemes"]["fy"]["century_pivot"] = json!(99);
                d
            },
            "naming.schemes.fy.century_pivot",
        ),
    ];
    for (d, path) in cases {
        only(&d, ErrorCode::InvalidValue, path);
    }
}

#[test]
fn anchor_day_above_28_hints_last() {
    let mut d = nrf();
    d["year"]["anchor"]["day"] = json!(31);
    let e = &Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec()[0];
    assert!(e.hint.as_deref().unwrap().contains("\"last\""));
}

#[test]
fn invalid_scheme_name_and_empty_schemes() {
    let mut d = nrf();
    let body = d["naming"]["schemes"]["fy"].clone();
    d["naming"]["schemes"] = json!({"FY": body});
    d["naming"]["default"] = json!("FY");
    only(&d, ErrorCode::InvalidValue, "naming.schemes.FY");

    let mut d = nrf();
    d["naming"]["schemes"] = json!({});
    assert_eq!(
        errors_of(&d),
        [
            (ErrorCode::DefaultSchemeMissing, "naming.default".into()),
            (ErrorCode::InvalidValue, "naming.schemes".into()),
        ]
    );
}

#[test]
fn unsupported_spec_version() {
    for v in [2, 0, -1] {
        let mut d = nrf();
        d["spec_version"] = json!(v);
        d["future_field"] = json!(true);
        only(&d, ErrorCode::UnsupportedSpecVersion, "spec_version");
    }
}

#[test]
fn unsupported_feature_for_every_reserved_part() {
    let mut d = nrf();
    d["exceptions"] =
        json!({"overrides": null, "history": [changes::entry("2030-04-01", 4, None)]});
    only(&d, ErrorCode::UnsupportedFeature, "exceptions.overrides");

    // stub stays reserved outside a week_pattern subdivision (ADR-0024).
    let mut d = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["subdivision"]["stub"] = json!({});
    only(&d, ErrorCode::UnsupportedFeature, "subdivision.stub");

    // special_periods is implemented in 0.3 (ADR-0034).
    let mut d = nrf();
    d["subdivision"]["special_periods"] = json!([]);
    only(&d, ErrorCode::InvalidType, "subdivision.special_periods");

    let mut d = nrf();
    d["subdivision"]["extra_week"]["standalone"] = json!(true);
    only(
        &d,
        ErrorCode::UnsupportedFeature,
        "subdivision.extra_week.standalone",
    );

    let mut d = nrf();
    d["subdivision"]["extra_week"]["by_year"] = json!({});
    only(
        &d,
        ErrorCode::UnsupportedFeature,
        "subdivision.extra_week.by_year",
    );

    let mut d = nrf();
    d["week"]["numbering"] = json!("first_full");
    only(&d, ErrorCode::UnsupportedFeature, "week.numbering");

    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["year_number"] = json!("table");
    // No longer reserved: ADR-0022 numbers table years by start, end or majority.
    only(&d, ErrorCode::InvalidValue, "naming.schemes.fy.year_number");

    // eras is implemented in 0.3 (ADR-0037): null means absent.
    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["eras"] = json!(null);
    assert!(Definition::from_json(&d.to_string()).is_ok());

    // ADR-0036 leaves first_full unscheduled; the hint for a reserved value says so.
    let mut d = nrf();
    d["week"]["numbering"] = json!("first_full");
    let e = &Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec()[0];
    assert!(e.hint.as_deref().unwrap().starts_with("not scheduled"));
}

/// A table year with a table subdivision: three fiscal years from 2024-07-16,
/// each with two listed periods.
fn table_years() -> Value {
    let mut d = nrf();
    d["year"] = json!({"type": "table", "boundaries": ["2024-07-16", "2025-07-17", "2026-07-17", "2027-07-17"]});
    d["subdivision"] = json!({
        "type": "table",
        "quarters": [1, 1],
        "boundaries": ["2024-07-16", "2025-01-01", "2025-07-17", "2026-01-01", "2026-07-17", "2027-01-01", "2027-07-17"]
    });
    d
}

#[test]
fn table_block_level_errors() {
    cal(&table_years());
    let mut d = table_years();
    d["year"]["boundaries"] = json!(["2024-07-16"]);
    only(&d, ErrorCode::InvalidValue, "year.boundaries");
    let mut d = table_years();
    d["year"]["boundaries"][1] = json!(20250717);
    only(&d, ErrorCode::InvalidType, "year.boundaries[1]");
    let mut d = table_years();
    d["year"]["boundaries"][3] = json!("10000-01-01");
    only(&d, ErrorCode::InvalidValue, "year.boundaries[3]");
    let mut d = table_years();
    d["year"]["boundaries"][0] = json!("0001-01-01");
    only(&d, ErrorCode::InvalidValue, "year.boundaries[0]");
    // Every entry not after its predecessor is reported.
    let mut d = table_years();
    d["subdivision"]["boundaries"] =
        json!(["2024-07-16", "2024-07-16", "2024-01-01", "2027-07-17"]);
    assert_eq!(
        errors_of(&d),
        [
            (
                ErrorCode::TableNotIncreasing,
                "subdivision.boundaries[1]".into()
            ),
            (
                ErrorCode::TableNotIncreasing,
                "subdivision.boundaries[2]".into()
            ),
        ]
    );
    let mut d = table_years();
    d["subdivision"] =
        json!({"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3]});
    only(&d, ErrorCode::UnsupportedCombination, "subdivision.type");
    let mut d = table_years();
    d["subdivision"]["extra_week"] = json!({"period": 1});
    only(&d, ErrorCode::UnknownField, "subdivision.extra_week");
}

#[test]
fn table_cross_block_errors() {
    let mut d = table_years();
    d["subdivision"]["boundaries"][0] = json!("2024-07-17");
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "subdivision.boundaries[0]",
    );
    let mut d = table_years();
    d["subdivision"]["boundaries"][6] = json!("2027-07-18");
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "subdivision.boundaries[6]",
    );
    let mut d = table_years();
    d["subdivision"]["boundaries"][2] = json!("2025-07-18");
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "subdivision.boundaries",
    );
    let mut d = table_years();
    d["subdivision"]["quarters"] = json!([1, 2]);
    only(&d, ErrorCode::QuartersSumMismatch, "subdivision.quarters");
    // Periods covering only the middle year narrow the calendar to it.
    let mut d = table_years();
    d["subdivision"]["boundaries"] = json!(["2025-07-17", "2026-01-01", "2026-07-17"]);
    let c = cal(&d);
    assert!(c.locate(common::d("2025-07-16")).is_err());
    assert_eq!(
        c.locate(common::d("2026-07-16")).unwrap().period.index,
        Some(2)
    );
    assert!(c.locate(common::d("2026-07-17")).is_err());
    // A fixed_date year whose years the periods do not start.
    let mut d = table_years();
    d["year"] = json!({"type": "fixed_date", "start": {"month": 7, "day": 16}});
    d["subdivision"]["boundaries"] = json!([
        "2024-07-16",
        "2025-01-01",
        "2025-07-17",
        "2026-01-01",
        "2026-07-16"
    ]);
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "subdivision.boundaries",
    );
}

#[test]
fn table_regimes_in_history() {
    // A table regime 0 that ends where its table ends, then a fixed-date rule.
    let mut d = table_years();
    d["exceptions"] = json!({"history": [{
        "from": "2027-07-17",
        "year": {"type": "fixed_date", "start": {"month": 7, "day": 17}},
        "subdivision": {"type": "calendar_months", "month_start_day": 17, "quarters": [6, 6]}
    }]});
    let c = cal(&d);
    assert_eq!(
        c.locate(common::d("2027-07-17")).unwrap().year.start,
        common::d("2027-07-17")
    );
    assert!(c.locate(common::d("2024-07-15")).is_err());
    // A change after the table's last year leaves a gap.
    d["exceptions"]["history"][0]["from"] = json!("2028-07-17");
    only(
        &d,
        ErrorCode::ChangeNotOnBoundary,
        "exceptions.history[0].from",
    );
    // An entry whose own table does not reach its from.
    let mut d = nrf();
    d["exceptions"] = json!({"history": [{
        "from": "2030-01-01",
        "year": table_years()["year"].clone(),
        "subdivision": table_years()["subdivision"].clone()
    }]});
    assert_eq!(
        errors_of(&d),
        [
            (
                ErrorCode::ChangeNotOnBoundary,
                "exceptions.history[0].from".into()
            ),
            (
                ErrorCode::ChangeNotOnBoundary,
                "exceptions.history[0].from".into()
            ),
        ]
    );
    // An entry whose table starts on its from is valid; one whose table
    // starts after its from is not.
    let mut d = fixed_date(7, 16, None, "monday", &[3, 3, 3, 3], "start");
    d["exceptions"] = json!({"history": [{
        "from": "2024-07-16",
        "year": table_years()["year"].clone(),
        "subdivision": table_years()["subdivision"].clone()
    }]});
    cal(&d);
    d["exceptions"]["history"][0]["from"] = json!("2023-07-16");
    let errors = errors_of(&d);
    assert!(
        errors.contains(&(
            ErrorCode::ChangeNotOnBoundary,
            "exceptions.history[0].from".into()
        )),
        "{errors:?}"
    );
}

#[test]
fn unsupported_combination_both_ways() {
    let mut d = nrf();
    d["subdivision"] =
        json!({"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3]});
    only(&d, ErrorCode::UnsupportedCombination, "subdivision.type");

    // A week_pattern inside a fixed_date year needs stub (ADR-0024).
    let mut d = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["subdivision"] = nrf()["subdivision"].clone();
    only(&d, ErrorCode::MissingField, "subdivision.stub");
}

fn stub_year(anchor: Value) -> Value {
    let mut d = fixed_date(1, 1, None, "sunday", &[3, 3, 3, 3], "start");
    d["subdivision"] = json!({
        "type": "week_pattern",
        "periods": [13, 13, 13, 13],
        "quarters": [1, 1, 1, 1],
        "stub": {"anchor": anchor, "absorb": "first_and_last"}
    });
    d
}

#[test]
fn stub_rules() {
    let near_april = json!({"month": 4, "day": 1, "rule": "nearest"});
    assert!(Definition::from_json(&stub_year(near_april.clone()).to_string()).is_ok());

    let mut d = nrf();
    d["subdivision"]["stub"] = json!({"anchor": near_april.clone(), "absorb": "first_and_last"});
    only(&d, ErrorCode::StubWithoutFixedYear, "subdivision.stub");

    let mut d = stub_year(near_april.clone());
    d["subdivision"]["extra_week"] = json!({"period": 4});
    only(
        &d,
        ErrorCode::UnsupportedCombination,
        "subdivision.extra_week",
    );

    let mut d = stub_year(near_april.clone());
    d["subdivision"]["stub"]["absorb"] = json!("last");
    only(&d, ErrorCode::InvalidValue, "subdivision.stub.absorb");

    let mut d = stub_year(near_april.clone());
    d["subdivision"]["stub"]["anchor"]["edge"] = json!("end");
    only(&d, ErrorCode::UnknownField, "subdivision.stub.anchor.edge");

    let mut d = stub_year(near_april);
    d["subdivision"]["periods"] = json!([13, 13, 13, 12]);
    only(&d, ErrorCode::WeeksSumMismatch, "subdivision.periods");

    // Period 1 would run to about 1 June, 152 days against a nominal 91.
    let d = stub_year(json!({"month": 6, "day": 1, "rule": "nearest"}));
    only(&d, ErrorCode::StubOutOfBounds, "subdivision.stub");
    // The last Saturday on or before 31 March gives Q1 84 to 90 days, so Q4
    // has 93 to 100 days, up to 9 more than its nominal 91.
    let d = stub_year(json!({"month": 3, "day": "last", "rule": "last"}));
    only(&d, ErrorCode::StubOutOfBounds, "subdivision.stub");
}

#[test]
fn weeks_sum_mismatch_has_the_layout_of_the_api_example() {
    // The message and hint wording is not API, only their place in the JSON.
    let mut d = nrf();
    d["subdivision"]["periods"][1] = json!(4);
    let out = json::validate(&d.to_string());
    let layout =
        r#"{"errors":[{"code":"WEEKS_SUM_MISMATCH","path":"subdivision.periods","message":""#;
    assert!(out.starts_with(layout), "{out}");
    assert!(out.ends_with(r#"","details":null}]}"#), "{out}");
    assert_eq!(out.matches(r#"","hint":""#).count(), 1, "{out}");
}

#[test]
fn quarters_sum_mismatch_in_both_subdivisions() {
    let mut d = nrf();
    d["subdivision"]["quarters"] = json!([3, 3, 3]);
    only(&d, ErrorCode::QuartersSumMismatch, "subdivision.quarters");
    let d = fixed_date(1, 1, None, "monday", &[4, 4, 3], "start");
    only(&d, ErrorCode::QuartersSumMismatch, "subdivision.quarters");
}

#[test]
fn extra_week_missing_and_out_of_range() {
    let mut d = nrf();
    d["subdivision"]
        .as_object_mut()
        .unwrap()
        .remove("extra_week");
    only(&d, ErrorCode::ExtraWeekMissing, "subdivision.extra_week");
    for p in [0, 13] {
        let mut d = nrf();
        d["subdivision"]["extra_week"]["period"] = json!(p);
        only(
            &d,
            ErrorCode::ExtraWeekOutOfRange,
            "subdivision.extra_week.period",
        );
    }
}

#[test]
fn short_month_policy_missing() {
    let d = fixed_date(1, 29, None, "monday", &[3, 3, 3, 3], "start");
    only(&d, ErrorCode::ShortMonthPolicyMissing, "year.short_month");
}

#[test]
fn subdivision_year_mismatch() {
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["subdivision"]["month_start_day"] = json!(2);
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "subdivision.month_start_day",
    );
}

#[test]
fn default_scheme_missing() {
    let mut d = nrf();
    d["naming"]["default"] = json!("retail");
    only(&d, ErrorCode::DefaultSchemeMissing, "naming.default");
}

#[test]
fn invalid_template_cases() {
    let path = "naming.schemes.fy.templates.";
    for (level, template) in [
        ("year", "Fiscal year"),
        ("year", "FY{yy_next}"),
        ("year", "FY{YYYY}"),
        ("year", "FY{yyyy"),
        ("year", "FY}{yyyy}"),
        ("year", "FY{{yyyy}}"),
        ("year", "Q{q} {yyyy}"),
        ("quarter", "Q{pp} {yyyy}"),
        ("quarter", "FY{yyyy}"),
        ("week", "W{q} {yyyy}"),
        // An index placeholder is allowed only at its own level, even when the
        // template also has the one it needs (spec/definition-v1.md, Templates).
        ("year", "P{pp} {yyyy}"),
        ("year", "W{ww} {yyyy}"),
        ("quarter", "Q{q} P{pp} {yyyy}"),
        ("period", "P{pp} W{ww} {yyyy}"),
    ] {
        let mut d = nrf();
        d["naming"]["schemes"]["fy"]["templates"] = json!({ level: template });
        only(&d, ErrorCode::InvalidTemplate, &format!("{path}{level}"));
    }
}

#[test]
fn century_pivot_needed_only_for_yy_without_yyyy() {
    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["templates"] = json!({"year": "FY{yy}"});
    only(
        &d,
        ErrorCode::CenturyPivotMissing,
        "naming.schemes.fy.century_pivot",
    );
    d["naming"]["schemes"]["fy"]["century_pivot"] = json!(2069);
    assert!(Definition::from_json(&d.to_string()).is_ok());

    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["templates"] = json!({"year": "FY {yyyy}-{yy_next}"});
    assert!(Definition::from_json(&d.to_string()).is_ok());
}

#[test]
fn year_number_collision_for_iso_weeks_numbered_by_start() {
    for rule in ["start", "end"] {
        let mut d = iso();
        d["naming"]["schemes"]["fy"]["year_number"] = json!(rule);
        let errors = Definition::from_json(&d.to_string())
            .unwrap_err()
            .into_vec();
        assert_eq!(errors.len(), 1, "{rule}");
        let e = &errors[0];
        assert_eq!(e.code, ErrorCode::YearNumberCollision);
        assert_eq!(e.path, "naming.schemes.fy.year_number");
        assert!(e.hint.as_deref().unwrap().contains("\"majority\""));
        let Some(Details::Years(years)) = &e.details else {
            panic!("no years")
        };
        assert!(!years.is_empty() && years.len() <= 5, "{years:?}");
    }
}

#[test]
fn collision_years_name_a_real_collision() {
    // ISO 2018 starts on Monday 1 January 2018 and ISO 2019 on Monday 31
    // December 2018, so "start" numbers both 2018.
    let mut d = iso();
    d["naming"]["schemes"]["fy"]["year_number"] = json!("start");
    let out: Value = serde_json::from_str(&json::validate(&d.to_string())).unwrap();
    let years = out["errors"][0]["details"]["years"].as_array().unwrap();
    let start = cal(&iso());
    for y in years {
        let n = y.as_i64().unwrap();
        // Under "start" a number is given twice or skipped; either way the
        // fiscal years around it start on both sides of 1 January.
        let a = start
            .period(fiscalclock::Level::Year, n as i32, None)
            .unwrap();
        let b = start
            .period(fiscalclock::Level::Year, n as i32 + 1, None)
            .unwrap();
        assert!(
            a.start.year() == b.start.year() || b.start.year() - a.start.year() == 2,
            "{a:?} {b:?}"
        );
    }
}

#[test]
fn majority_tie_for_a_fixed_year_starting_2_july() {
    // 2 July to 31 December holds 183 days, and 1 January to 1 July of a leap
    // year holds 183 more.
    let d = fixed_date(7, 2, None, "monday", &[3, 3, 3, 3], "majority");
    let errors = Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec();
    assert_eq!(errors[0].code, ErrorCode::MajorityTie);
    assert_eq!(errors[0].path, "naming.schemes.fy.year_number");
    assert!(matches!(&errors[0].details, Some(Details::Years(y)) if y.len() <= 5));
    let ok = fixed_date(7, 2, None, "monday", &[3, 3, 3, 3], "start");
    assert!(Definition::from_json(&ok.to_string()).is_ok());
}

#[test]
fn errors_are_collected_and_sorted_by_path_then_code() {
    let mut d = nrf();
    d["week"]["starts_on"] = json!("funday");
    d["subdivision"]["periods"][0] = json!(5);
    d["naming"]["default"] = json!("zz");
    d["aaa"] = json!(1);
    d["year"]["anchor"].as_object_mut().unwrap().remove("rule");
    assert_eq!(
        errors_of(&d),
        [
            (ErrorCode::UnknownField, "aaa".into()),
            (ErrorCode::DefaultSchemeMissing, "naming.default".into()),
            (ErrorCode::WeeksSumMismatch, "subdivision.periods".into()),
            (ErrorCode::InvalidValue, "week.starts_on".into()),
            (ErrorCode::MissingField, "year.anchor.rule".into()),
        ]
    );
}

#[test]
fn canonical_form_ignores_order_whitespace_schema_and_defaults() {
    let a = cal(&nrf());
    let mut b = nrf();
    b["$schema"] = json!("https://example.invalid/schema.json");
    b["naming"]["schemes"]["fy"]["offset"] = json!(0);
    b["naming"]["schemes"]["fy"]["century_pivot"] = json!(null);
    let pretty = serde_json::to_string_pretty(&b).unwrap();
    let b = FiscalCalendar::from_json(&pretty).unwrap();
    assert_eq!(a.calendar_id(), b.calendar_id());
    assert_eq!(a.canonical_json(), b.canonical_json());
    let again = FiscalCalendar::from_json(a.canonical_json()).unwrap();
    assert_eq!(again.canonical_json(), a.canonical_json());
    assert_eq!(a.calendar_id().len(), 16);
    assert!(!a.canonical_json().contains("short_month"));

    let mut c = nrf();
    c["subdivision"]["extra_week"]["period"] = json!(11);
    assert_ne!(cal(&c).calendar_id(), a.calendar_id());
}

#[test]
fn canonical_form_escapes_control_characters_and_keeps_utf8() {
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["naming"]["schemes"]["fy"]["templates"] = json!({"year": "\u{1}é\t\"\\{yyyy}\u{7f}"});
    let c = cal(&d);
    assert!(
        c.canonical_json()
            .contains(r#""year":"\u0001é\t\"\\{yyyy}"#),
        "{}",
        c.canonical_json()
    );
    assert!(c.canonical_json().contains("\"short_month\":null"));
}

// ---- exceptions.history (0.2.0) ----

/// P&G Hygiene and Health Care's calendar (see `changes`) with `edit` applied
/// to its only history entry.
fn pg_with(edit: impl FnOnce(&mut Value)) -> Value {
    let mut d = changes::pg();
    edit(&mut d["exceptions"]["history"][0]);
    d
}

fn errors_and_hints(def: &Value) -> Vec<(ErrorCode, String, String)> {
    Definition::from_json(&def.to_string())
        .expect_err("definition should be rejected")
        .into_vec()
        .into_iter()
        .map(|e| (e.code, e.path, e.hint.unwrap_or_default()))
        .collect()
}

#[test]
fn the_filer_timelines_validate() {
    for (name, def) in changes::all() {
        let result = Definition::from_json(&def.to_string());
        assert!(result.is_ok(), "{name}: {:?}", result.err());
    }
}

#[test]
fn exceptions_block_level_errors() {
    let h = "exceptions.history";
    let cases: Vec<(Value, ErrorCode, String)> = vec![
        (
            {
                let mut d = nrf();
                d["exceptions"] = json!(5);
                d
            },
            ErrorCode::InvalidType,
            "exceptions".into(),
        ),
        (
            {
                let mut d = nrf();
                d["exceptions"] = json!({});
                d
            },
            ErrorCode::MissingField,
            h.into(),
        ),
        (
            {
                let mut d = nrf();
                d["exceptions"] = json!({"history": []});
                d
            },
            ErrorCode::InvalidValue,
            h.into(),
        ),
        (
            {
                let mut d = nrf();
                d["exceptions"] = json!({"history": null});
                d
            },
            ErrorCode::InvalidType,
            h.into(),
        ),
        (
            {
                let mut d = changes::pg();
                d["exceptions"]["transitions"] = json!([]);
                d
            },
            ErrorCode::UnknownField,
            "exceptions.transitions".into(),
        ),
        (
            {
                let mut d = changes::pg();
                d["exceptions"]["history"][0] = json!("2025-04-01");
                d
            },
            ErrorCode::InvalidType,
            format!("{h}[0]"),
        ),
        (
            pg_with(|e| e["week"] = json!({"starts_on": "sunday", "numbering": "contains_start"})),
            ErrorCode::UnknownField,
            format!("{h}[0].week"),
        ),
        (
            pg_with(|e| e["naming"] = json!({})),
            ErrorCode::UnknownField,
            format!("{h}[0].naming"),
        ),
        (
            pg_with(|e| {
                e.as_object_mut().unwrap().remove("from");
            }),
            ErrorCode::MissingField,
            format!("{h}[0].from"),
        ),
        (
            pg_with(|e| {
                e.as_object_mut().unwrap().remove("subdivision");
            }),
            ErrorCode::MissingField,
            format!("{h}[0].subdivision"),
        ),
        (
            pg_with(|e| e["from"] = json!(20250401)),
            ErrorCode::InvalidType,
            format!("{h}[0].from"),
        ),
        (
            pg_with(|e| e["transition"] = json!("2024-07-01")),
            ErrorCode::InvalidType,
            format!("{h}[0].transition"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["extra_week"] = json!({"period": 1})),
            ErrorCode::UnknownField,
            format!("{h}[0].transition.subdivision.extra_week"),
        ),
        (
            pg_with(|e| e["transition"]["end"] = json!("2025-03-31")),
            ErrorCode::UnknownField,
            format!("{h}[0].transition.end"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["type"] = json!("anchored")),
            ErrorCode::UnsupportedCombination,
            format!("{h}[0].transition.subdivision.type"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["type"] = json!("table")),
            ErrorCode::InvalidValue,
            format!("{h}[0].transition.subdivision.type"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["stub"] = json!({})),
            ErrorCode::UnsupportedFeature,
            format!("{h}[0].transition.subdivision.stub"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["special_periods"] = json!([])),
            ErrorCode::UnsupportedCombination,
            format!("{h}[0].transition.subdivision.special_periods"),
        ),
        (
            pg_with(|e| e["transition"]["subdivision"]["month_start_day"] = json!(29)),
            ErrorCode::InvalidValue,
            format!("{h}[0].transition.subdivision.month_start_day"),
        ),
        (
            pg_with(|e| {
                e["transition"]["subdivision"] =
                    json!({"type": "week_pattern", "periods": [], "quarters": [1]});
            }),
            ErrorCode::InvalidValue,
            format!("{h}[0].transition.subdivision.periods"),
        ),
        (
            pg_with(|e| {
                e["transition"]["subdivision"] =
                    json!({"type": "week_pattern", "periods": [13, 13, 13], "quarters": [1, 1]});
            }),
            ErrorCode::QuartersSumMismatch,
            format!("{h}[0].transition.subdivision.quarters"),
        ),
        (
            pg_with(|e| e["transition"]["start"] = json!("2025-04-01")),
            ErrorCode::InvalidValue,
            format!("{h}[0].transition.start"),
        ),
        (
            pg_with(|e| e["transition"]["start"] = json!("2026-01-01")),
            ErrorCode::InvalidValue,
            format!("{h}[0].transition.start"),
        ),
        (
            pg_with(|e| {
                e["year"]["start"]["day"] = json!(31);
                e["subdivision"]["month_start_day"] = json!(31);
            }),
            ErrorCode::ShortMonthPolicyMissing,
            format!("{h}[0].year.short_month"),
        ),
        (
            pg_with(|e| e["subdivision"]["month_start_day"] = json!(2)),
            ErrorCode::SubdivisionYearMismatch,
            format!("{h}[0].subdivision.month_start_day"),
        ),
        (
            pg_with(|e| e["subdivision"] = nrf()["subdivision"].clone()),
            ErrorCode::MissingField,
            format!("{h}[0].subdivision.stub"),
        ),
        (
            pg_with(|e| e["subdivision"]["quarters"] = json!([6, 6, 1])),
            ErrorCode::QuartersSumMismatch,
            format!("{h}[0].subdivision.quarters"),
        ),
        (
            pg_with(|e| e["subdivision"]["stub"] = json!({})),
            ErrorCode::UnsupportedFeature,
            format!("{h}[0].subdivision.stub"),
        ),
        (
            pg_with(|e| {
                e["year"] = json!({"type": "table", "boundaries": ["2025-04-01", "2026-04-01"]})
            }),
            ErrorCode::UnsupportedCombination,
            format!("{h}[0].subdivision.type"),
        ),
    ];
    for (d, code, path) in cases {
        only(&d, code, &path);
    }
}

#[test]
fn exceptions_dates_are_strict_and_bounded() {
    for bad in [
        "2025-4-1",
        "2025-02-29",
        "2025-04-01T00:00:00",
        "0001-12-31",
        "9999-01-01",
        "",
    ] {
        only(
            &pg_with(|e| e["from"] = json!(bad)),
            ErrorCode::InvalidValue,
            "exceptions.history[0].from",
        );
        only(
            &pg_with(|e| e["transition"]["start"] = json!(bad)),
            ErrorCode::InvalidValue,
            "exceptions.history[0].transition.start",
        );
    }
}

#[test]
fn reserved_overrides_is_unsupported_even_when_null() {
    let mut d = changes::pg();
    d["exceptions"]["overrides"] = Value::Null;
    only(&d, ErrorCode::UnsupportedFeature, "exceptions.overrides");
    let e = &Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec()[0];
    assert!(e.hint.as_deref().unwrap().starts_with("not scheduled"));
}

#[test]
fn exceptions_overlap_is_reported_at_the_change_point() {
    // Siemens (see `changes`) plus a second entry whose change is on or before
    // the first entry's from, 2026-04-01.
    let mut d = changes::siemens();
    d["exceptions"]["history"]
        .as_array_mut()
        .unwrap()
        .push(changes::entry("2025-04-01", 4, None));
    only(
        &d,
        ErrorCode::ExceptionsOverlap,
        "exceptions.history[1].from",
    );

    let mut d = changes::siemens();
    d["exceptions"]["history"]
        .as_array_mut()
        .unwrap()
        .push(changes::entry(
            "2027-01-01",
            1,
            Some(("2026-04-01", &[3, 3, 3])),
        ));
    only(
        &d,
        ErrorCode::ExceptionsOverlap,
        "exceptions.history[1].transition.start",
    );

    // A year later the change falls on the first day of the previous rule's
    // second year: valid.
    let mut d = changes::siemens();
    d["exceptions"]["history"]
        .as_array_mut()
        .unwrap()
        .push(changes::entry(
            "2028-01-01",
            1,
            Some(("2027-04-01", &[3, 3, 3])),
        ));
    let result = Definition::from_json(&d.to_string());
    assert!(result.is_ok(), "{:?}", result.err());
}

#[test]
fn change_not_on_boundary_for_the_previous_and_the_own_rule() {
    // The transition starts on 1 August, which no July to June year does.
    let d = pg_with(|e| {
        e["transition"]["start"] = json!("2024-08-01");
        e["transition"]["subdivision"]["quarters"] = json!([3, 3, 2]);
    });
    let errors = errors_and_hints(&d);
    assert_eq!(errors.len(), 1, "{errors:?}");
    assert_eq!(
        (errors[0].0, errors[0].1.as_str()),
        (
            ErrorCode::ChangeNotOnBoundary,
            "exceptions.history[0].transition.start"
        )
    );
    // The hint names the year starts either side and picks neither.
    assert!(errors[0].2.contains("2024-07-01") && errors[0].2.contains("2025-07-01"));

    // from is 1 May, which no April to March year starts on.
    let d = pg_with(|e| {
        e["from"] = json!("2025-05-01");
        e["transition"]["subdivision"]["quarters"] = json!([3, 3, 3, 1]);
    });
    let errors = errors_and_hints(&d);
    assert_eq!(errors.len(), 1, "{errors:?}");
    assert_eq!(
        (errors[0].0, errors[0].1.as_str()),
        (ErrorCode::ChangeNotOnBoundary, "exceptions.history[0].from")
    );
    assert!(errors[0].2.contains("2025-04-01") && errors[0].2.contains("2026-04-01"));

    // Without a transition, a from on neither rule's boundary fails both
    // checks at the same path, the previous rule's first.
    let mut d = changes::fixed(7, "start", "FY{yyyy}");
    d["exceptions"] = json!({"history": [changes::entry("2025-03-01", 4, None)]});
    let errors = errors_and_hints(&d);
    assert_eq!(
        errors
            .iter()
            .map(|(c, p, _)| (*c, p.as_str()))
            .collect::<Vec<_>>(),
        [
            (ErrorCode::ChangeNotOnBoundary, "exceptions.history[0].from"),
            (ErrorCode::ChangeNotOnBoundary, "exceptions.history[0].from"),
        ]
    );
    // The first hint names the July years around 1 March 2025, the second
    // the April years.
    assert!(errors[0].2.contains("2024-07-01") && errors[0].2.contains("2025-07-01"));
    assert!(errors[1].2.contains("2024-04-01") && errors[1].2.contains("2025-04-01"));
}

#[test]
fn calendar_months_transition_must_fit_its_dates() {
    // The quarters check needs whole months, so it is not also reported.
    let d = pg_with(|e| e["transition"]["subdivision"]["month_start_day"] = json!(2));
    only(
        &d,
        ErrorCode::SubdivisionYearMismatch,
        "exceptions.history[0].transition.subdivision.month_start_day",
    );
    let d = pg_with(|e| e["transition"]["subdivision"]["quarters"] = json!([3, 3, 3, 3]));
    only(
        &d,
        ErrorCode::QuartersSumMismatch,
        "exceptions.history[0].transition.subdivision.quarters",
    );
}

#[test]
fn calendar_months_transition_needs_month_start_day_on_both_dates() {
    // July years starting on the 15th, then April years starting on the 1st,
    // through a transition from 15 July 2024 to 31 March 2025. Each of the
    // transition's dates is a year start of its rule, but they fall on
    // different days of the month, so no month_start_day fits both.
    let mut d = changes::fixed(7, "start", "FY{yyyy}");
    d["year"]["start"]["day"] = json!(15);
    d["subdivision"]["month_start_day"] = json!(15);
    let base = changes::with_history(
        d,
        vec![changes::entry(
            "2025-04-01",
            4,
            Some(("2024-07-15", &[3, 3, 3])),
        )],
    );
    let path = "exceptions.history[0].transition.subdivision.month_start_day";
    for day in [15, 1] {
        let mut d = base.clone();
        d["exceptions"]["history"][0]["transition"]["subdivision"]["month_start_day"] = json!(day);
        only(&d, ErrorCode::SubdivisionYearMismatch, path);
    }
}

#[test]
fn extra_week_errors_in_a_history_entry() {
    let path = "exceptions.history[0].subdivision.extra_week";
    let mut d = changes::retail_to_september();
    d["exceptions"]["history"][0]["subdivision"]
        .as_object_mut()
        .unwrap()
        .remove("extra_week");
    only(&d, ErrorCode::ExtraWeekMissing, path);
    for p in [0, 13] {
        let mut d = changes::retail_to_september();
        d["exceptions"]["history"][0]["subdivision"]["extra_week"]["period"] = json!(p);
        only(
            &d,
            ErrorCode::ExtraWeekOutOfRange,
            &format!("{path}.period"),
        );
    }
}

#[test]
fn week_pattern_transition_must_fit_its_dates() {
    let base = changes::retail_to_september();
    let t = "exceptions.history[0].transition";

    let mut d = base.clone();
    d["exceptions"]["history"][0]["transition"]["subdivision"]["periods"][7] = json!(5);
    only(
        &d,
        ErrorCode::WeeksSumMismatch,
        &format!("{t}.subdivision.periods"),
    );

    // Starts on a Monday, 237 days before from: one mismatch for both faults,
    // and no weeks check because the length is not whole weeks.
    let mut d = base;
    d["exceptions"]["history"][0]["transition"]["start"] = json!("2024-02-05");
    assert_eq!(
        errors_of(&d),
        [
            (ErrorCode::ChangeNotOnBoundary, format!("{t}.start")),
            (
                ErrorCode::SubdivisionYearMismatch,
                format!("{t}.subdivision.type")
            ),
        ]
    );

    // Whole weeks from the wrong weekday: the weeks are still counted.
    // 2025-01-01 is a Wednesday and 2025-04-02 is 13 weeks later.
    let mut d = changes::fixed(1, "start", "FY{yyyy}");
    d["exceptions"] = json!({"history": [{
        "from": "2025-04-02",
        "transition": {"start": "2025-01-01", "subdivision": {
            "type": "week_pattern", "periods": [4, 4, 4], "quarters": [3]}},
        "year": {"type": "fixed_date", "start": {"month": 4, "day": 2}},
        "subdivision": {"type": "calendar_months", "month_start_day": 2, "quarters": [3, 3, 3, 3]}
    }]});
    assert_eq!(
        errors_of(&d),
        [
            (
                ErrorCode::WeeksSumMismatch,
                format!("{t}.subdivision.periods")
            ),
            (
                ErrorCode::SubdivisionYearMismatch,
                format!("{t}.subdivision.type")
            ),
        ]
    );
}

#[test]
fn cross_block_checks_wait_for_every_block_and_numbering_waits_for_them() {
    // A block-level error anywhere hides the cross-block errors.
    let mut d = pg_with(|e| e["from"] = json!("2025-05-01"));
    d["naming"]["default"] = json!("missing");
    only(&d, ErrorCode::DefaultSchemeMissing, "naming.default");

    let mut d = changes::siemens();
    d["exceptions"]["history"]
        .as_array_mut()
        .unwrap()
        .push(changes::entry("2025-04-01", 4, None));
    d["exceptions"]["history"][0]["transition"]["start"] = json!("2026-04-01");
    only(
        &d,
        ErrorCode::InvalidValue,
        "exceptions.history[0].transition.start",
    );

    // A cross-block error hides numbering errors: ISO week years numbered by
    // "start" collide, but only the misplaced change is reported.
    let mut d = iso();
    d["naming"]["schemes"]["fy"]["year_number"] = json!("start");
    d["exceptions"] = json!({"history": [{
        "from": "2030-01-02",
        "year": d["year"].clone(),
        "subdivision": d["subdivision"].clone()
    }]});
    assert_eq!(
        errors_of(&d),
        [
            (
                ErrorCode::ChangeNotOnBoundary,
                "exceptions.history[0].from".into()
            ),
            (
                ErrorCode::ChangeNotOnBoundary,
                "exceptions.history[0].from".into()
            ),
        ]
    );
}

#[test]
fn numbers_may_skip_only_at_a_change() {
    // Siemens numbered by "start" goes 2023, 2024 (transition), 2026.
    assert!(Definition::from_json(&changes::siemens().to_string()).is_ok());

    // A three-month transition in calendar year 2025 after January to
    // December years: "start" gives 2024, 2025, 2025.
    let mut d = changes::fixed(1, "start", "FY{yyyy}");
    d["exceptions"] =
        json!({"history": [changes::entry("2025-04-01", 4, Some(("2025-01-01", &[3])))]});
    let errors = Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec();
    assert_eq!(errors.len(), 1, "{errors:?}");
    assert_eq!(errors[0].code, ErrorCode::YearNumberCollision);
    assert_eq!(errors[0].path, "naming.schemes.fy.year_number");
    assert_eq!(errors[0].details, Some(Details::Years(vec![2025])));
    assert!(errors[0].hint.as_deref().unwrap().contains("\"end\""));

    // The offset is included in details.years.
    d["naming"]["schemes"]["fy"]["offset"] = json!(1);
    let errors = Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec();
    assert_eq!(errors[0].details, Some(Details::Years(vec![2026])));
}

#[test]
fn majority_tie_covers_a_transition_without_a_majority_year() {
    // 1 January 2023 to 30 June 2025 is 365 + 366 + 181 days, so no calendar
    // year holds more than half of the 912.
    let mut d = changes::fixed(1, "majority", "FY{yyyy}");
    d["exceptions"] =
        json!({"history": [changes::entry("2025-07-01", 7, Some(("2023-01-01", &[3; 10])))]});
    let errors = Definition::from_json(&d.to_string())
        .unwrap_err()
        .into_vec();
    assert_eq!(errors.len(), 1, "{errors:?}");
    assert_eq!(errors[0].code, ErrorCode::MajorityTie);
    assert_eq!(errors[0].details, Some(Details::Years(vec![2023])));
}

/// The broadcast calendar's `anchored` subdivision (ADR-0033), with the year
/// anchor that agrees with it.
fn broadcast() -> Value {
    json!({
        "spec_version": 1,
        "year": {"type": "week_based", "anchor": {"month": 12, "day": "last", "rule": "last", "edge": "end"}},
        "week": {"starts_on": "monday", "numbering": "contains_start"},
        "subdivision": {
            "type": "anchored",
            "months": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
            "anchor": {"day": "last", "rule": "last"},
            "quarters": [3, 3, 3, 3]
        },
        "naming": {"default": "fy", "schemes": {"fy": {"year_number": "end", "templates": {"year": "FY{yyyy}"}}}}
    })
}

#[test]
fn anchored_subdivision_block_checks() {
    assert!(Definition::from_json(&broadcast().to_string()).is_ok());

    let mut d = broadcast();
    d["year"] = json!({"type": "fixed_date", "start": {"month": 1, "day": 1}});
    only(&d, ErrorCode::UnsupportedCombination, "subdivision.type");

    let mut d = broadcast();
    d["year"] = json!({"type": "table", "boundaries": ["2024-01-01", "2025-01-01"]});
    only(&d, ErrorCode::UnsupportedCombination, "subdivision.type");

    let mut d = broadcast();
    d["subdivision"]["months"] = json!([3, 6, 9, 12, 1]);
    assert_eq!(
        errors_of(&d),
        [(ErrorCode::InvalidValue, String::from("subdivision.months"))]
    );

    let mut d = broadcast();
    d["subdivision"]["months"] = json!("monthly");
    only(&d, ErrorCode::InvalidType, "subdivision.months");

    let mut d = broadcast();
    d["subdivision"]["months"][0] = json!(0);
    only(&d, ErrorCode::InvalidValue, "subdivision.months[0]");

    let mut d = broadcast();
    d["subdivision"]["quarters"] = json!([4, 4, 4, 1]);
    only(&d, ErrorCode::QuartersSumMismatch, "subdivision.quarters");

    let mut d = broadcast();
    d["subdivision"]["extra_week"] = json!({"period": 12});
    only(&d, ErrorCode::UnknownField, "subdivision.extra_week");

    let mut d = broadcast();
    d["subdivision"]["anchor"]["edge"] = json!("end");
    only(&d, ErrorCode::UnknownField, "subdivision.anchor.edge");

    let mut d = broadcast();
    d["subdivision"]["anchor"]["rule"] = json!("closest");
    only(&d, ErrorCode::InvalidValue, "subdivision.anchor.rule");

    let mut d = broadcast();
    d["subdivision"]["special_periods"] = json!(2);
    assert!(Definition::from_json(&d.to_string()).is_ok());
}

#[test]
fn special_periods_checks() {
    for n in [1, 4] {
        let mut d = nrf();
        d["subdivision"]["special_periods"] = json!(n);
        assert!(Definition::from_json(&d.to_string()).is_ok());
    }
    // null means absent and keeps the canonical form and calendar_id.
    let mut d = nrf();
    d["subdivision"]["special_periods"] = json!(null);
    let with_null = Definition::from_json(&d.to_string()).unwrap();
    let without = Definition::from_json(&nrf().to_string()).unwrap();
    assert_eq!(with_null.calendar_id(), without.calendar_id());
    let mut d = nrf();
    d["subdivision"]["special_periods"] = json!(2);
    let with = Definition::from_json(&d.to_string()).unwrap();
    assert!(with.canonical_json().contains("\"special_periods\":2"));
    assert_ne!(with.calendar_id(), without.calendar_id());

    for (v, code) in [
        (json!(0), ErrorCode::InvalidValue),
        (json!(5), ErrorCode::InvalidValue),
        (json!(1.5), ErrorCode::InvalidType),
        (json!("2"), ErrorCode::InvalidType),
    ] {
        let mut d = nrf();
        d["subdivision"]["special_periods"] = v;
        only(&d, code, "subdivision.special_periods");
    }
    let mut d = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["subdivision"]["special_periods"] = json!(3);
    assert!(Definition::from_json(&d.to_string()).is_ok());
    d["exceptions"] = json!({"history": [{
        "from": "2026-01-01",
        "year": d["year"],
        "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3], "special_periods": 9}
    }]});
    only(
        &d,
        ErrorCode::InvalidValue,
        "exceptions.history[0].subdivision.special_periods",
    );
}

#[test]
fn rule_conflict_lists_every_conflicting_year_at_the_prefixed_path() {
    // Care.com's rules as written (ADR-0033): the quarter rule's last
    // period ends on the Saturday nearest 31 December, the year on the last
    // Saturday on or before it.
    let mut care = broadcast();
    care["week"]["starts_on"] = json!("sunday");
    care["subdivision"] = json!({
        "type": "anchored",
        "months": [3, 6, 9, 12],
        "anchor": {"day": "last", "rule": "nearest"},
        "quarters": [1, 1, 1, 1]
    });
    let errors = Definition::from_json(&care.to_string())
        .unwrap_err()
        .into_vec();
    assert_eq!(errors.len(), 1);
    assert_eq!(errors[0].code, ErrorCode::RuleConflict);
    assert_eq!(errors[0].path, "subdivision.anchor");
    let Some(fiscalclock::Details::Conflicts(years)) = &errors[0].details else {
        panic!("RULE_CONFLICT without its years");
    };
    let d = |s: &str| fiscalclock::Date::parse_iso(s).unwrap();
    assert!(years.contains(&fiscalclock::RuleConflict {
        start: d("2024-12-29"),
        end_exclusive: d("2025-12-28"),
        subdivision_end_exclusive: Some(d("2026-01-04")),
    }));
    assert_eq!(years.len(), 4275);
    assert_eq!(years.last().unwrap().subdivision_end_exclusive, None);

    // In a history entry the path is prefixed.
    let mut d = broadcast();
    d["exceptions"] = json!({"history": [{
        "from": "2024-01-01",
        "year": care["year"],
        "subdivision": care["subdivision"]
    }]});
    d["week"]["starts_on"] = json!("sunday");
    d["year"] = care["year"].clone();
    d["subdivision"] = json!({"type": "week_pattern", "periods": [13, 13, 13, 13], "quarters": [1, 1, 1, 1], "extra_week": {"period": 4}});
    let errors = errors_of(&d);
    assert!(
        errors.contains(&(
            ErrorCode::RuleConflict,
            String::from("exceptions.history[0].subdivision.anchor")
        )),
        "{errors:?}"
    );
}

#[test]
fn era_checks() {
    let eras = json!({"year_one": "元", "list": [
        {"name": "平成", "year_one": 1989, "first_year": 1989},
        {"name": "令和", "year_one": 2019, "first_year": 2019}
    ]});
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["naming"]["schemes"]["fy"]["eras"] = eras.clone();
    d["naming"]["schemes"]["fy"]["templates"] =
        json!({"year": "{era}{era_year}年度", "quarter": "{era_year}{era}Q{q}"});
    let with = Definition::from_json(&d.to_string()).unwrap();
    assert!(
        with.canonical_json()
            .contains("\"eras\":{\"list\":[{\"first_year\":1989")
    );

    // Templates with eras keep {yyyy} too.
    d["naming"]["schemes"]["fy"]["templates"]["year"] = json!("{yyyy} {era}{era_year}");
    assert!(Definition::from_json(&d.to_string()).is_ok());

    for (template, ok) in [
        ("{era}年度", false),
        ("{era_year}年度", false),
        ("FY{yyyy}", true),
    ] {
        d["naming"]["schemes"]["fy"]["templates"]["year"] = json!(template);
        let got = Definition::from_json(&d.to_string());
        assert_eq!(got.is_ok(), ok, "{template}");
    }
    d["naming"]["schemes"]["fy"]["templates"]["year"] = json!("{era}{era_year}年度");
    let mut e = d.clone();
    e["naming"]["schemes"]["fy"]["eras"]["list"][0]["year_one"] = json!("1989");
    only(
        &e,
        ErrorCode::InvalidType,
        "naming.schemes.fy.eras.list[0].year_one",
    );
    let mut e = d.clone();
    e["naming"]["schemes"]["fy"]["eras"]["extra"] = json!(1);
    only(&e, ErrorCode::UnknownField, "naming.schemes.fy.eras.extra");
    let mut e = d.clone();
    e["naming"]["schemes"]["fy"]["eras"]["list"][1]["name"] = json!("");
    only(
        &e,
        ErrorCode::InvalidValue,
        "naming.schemes.fy.eras.list[1].name",
    );
}

/// The one error at `path` with `code`, for checks of its message or hint.
fn error_at(def: &Value, code: ErrorCode, path: &str) -> fiscalclock::Error {
    Definition::from_json(&def.to_string())
        .unwrap_err()
        .into_vec()
        .into_iter()
        .find(|e| e.code == code && e.path == path)
        .unwrap_or_else(|| panic!("no {code} at {path}: {def}"))
}

fn words(text: &str) -> Vec<&str> {
    text.split(|c: char| !c.is_alphanumeric())
        .filter(|w| !w.is_empty())
        .collect()
}

#[test]
fn an_anchor_day_text_other_than_last_is_an_invalid_value() {
    let mut d = nrf();
    d["year"]["anchor"]["day"] = json!("first");
    only(&d, ErrorCode::InvalidValue, "year.anchor.day");
}

#[test]
fn weeks_sum_mismatch_hint_gives_the_direction_and_count() {
    // nrf's periods sum to 52; period 2 has 5 weeks.
    for (weeks, verb, count) in [
        (4, "add", "one"),
        (3, "add", "2"),
        (6, "remove", "one"),
        (7, "remove", "2"),
    ] {
        let mut d = nrf();
        d["subdivision"]["periods"][1] = json!(weeks);
        let e = error_at(&d, ErrorCode::WeeksSumMismatch, "subdivision.periods");
        let hint = e.hint.unwrap();
        let w = words(&hint);
        assert!(w.contains(&verb) && w.contains(&count), "{weeks}: {hint}");
    }
}

#[test]
fn scheme_names_follow_the_pattern() {
    // spec/definition-v1.md, Naming: ^[a-z][a-z0-9_]{0,31}$.
    for (name, valid) in [
        ("fy_2", true),
        ("fy2", true),
        ("2fy", false),
        ("_fy", false),
        ("fy-x", false),
    ] {
        let mut d = nrf();
        let body = d["naming"]["schemes"]["fy"].clone();
        d["naming"]["schemes"] = json!({ name: body });
        d["naming"]["default"] = json!(name);
        if valid {
            assert!(Definition::from_json(&d.to_string()).is_ok(), "{name}");
        } else {
            only(
                &d,
                ErrorCode::InvalidValue,
                &format!("naming.schemes.{name}"),
            );
        }
    }
}

#[test]
fn era_years_reach_every_year_number_and_fit_32_bits() {
    // With offset at its limit of 1,000,000,000, fiscal year 9999 is numbered
    // 1,000,009,999 (spec/definition-v1.md, Naming), so an era can start there.
    // Like year numbers, era years must fit a 32-bit integer.
    let path = "naming.schemes.fy.eras.list[0].year_one";
    for (year, valid) in [
        (1_000_009_999i64, true),
        (-1_000_009_999, true),
        (2_147_483_648, false),
    ] {
        let mut d = nrf();
        d["naming"]["schemes"]["fy"]["eras"] = json!({"year_one": "1", "list": [
            {"name": "A", "year_one": year, "first_year": year.max(1_000_009_999)}
        ]});
        if valid {
            assert!(Definition::from_json(&d.to_string()).is_ok(), "{year}");
        } else {
            assert!(
                errors_of(&d).contains(&(ErrorCode::InvalidValue, path.into())),
                "{year}"
            );
        }
    }
}

#[test]
fn a_non_integer_number_is_named_as_such() {
    // The wording is not API; the message tells 1.5 from 2.
    for (value, non_integer) in [(json!(1.5), true), (json!(2), false)] {
        let mut d = nrf();
        d["week"]["starts_on"] = value.clone();
        let e = error_at(&d, ErrorCode::InvalidType, "week.starts_on");
        assert_eq!(
            e.message.contains("non-integer"),
            non_integer,
            "{value}: {}",
            e.message
        );
    }
}

#[test]
fn reserved_stub_hint_points_to_week_pattern() {
    let mut d = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["subdivision"]["stub"] = json!({});
    let e = error_at(&d, ErrorCode::UnsupportedFeature, "subdivision.stub");
    assert!(e.hint.unwrap().contains("week_pattern"));
}

#[test]
fn month_start_day_mismatch_names_the_transition_and_the_day() {
    // pg: a calendar_months transition from 2024-07-01, with from 2025-04-01.
    let path = "exceptions.history[0].transition.subdivision.month_start_day";
    let mut d = changes::pg();
    d["exceptions"]["history"][0]["transition"]["subdivision"]["month_start_day"] = json!(2);
    let e = error_at(&d, ErrorCode::SubdivisionYearMismatch, path);
    assert!(
        e.message.contains("2024-07-01") && e.message.contains("2025-03-31"),
        "{}",
        e.message
    );
    assert_eq!(
        words(e.hint.as_deref().unwrap()).last(),
        Some(&"1"),
        "{e:?}"
    );
    // Dates on different days of the month: no single day fits.
    d["exceptions"]["history"][0]["transition"]["start"] = json!("2024-07-02");
    d["exceptions"]["history"][0]["transition"]["subdivision"]["month_start_day"] = json!(1);
    let e = error_at(&d, ErrorCode::SubdivisionYearMismatch, path);
    assert!(!e.hint.unwrap().chars().any(|c| c.is_ascii_digit()));
}

fn dates_in(text: &str) -> Vec<String> {
    text.split(|c: char| !c.is_ascii_digit() && c != '-')
        .filter(|w| fiscalclock::Date::parse_iso(w).is_some())
        .map(String::from)
        .collect()
}

#[test]
fn table_boundary_hints_name_the_years_around_it() {
    // table_years lists fiscal years from 2024-07-16 to 2027-07-16.
    for (k, entry, named) in [
        (0, "2024-07-17", ["2024-07-16", "2025-07-17"]),
        (0, "2024-07-15", ["2024-07-16", "2027-07-16"]),
        (6, "2027-07-18", ["2024-07-16", "2027-07-16"]),
    ] {
        let mut d = table_years();
        d["subdivision"]["boundaries"][k] = json!(entry);
        let e = error_at(
            &d,
            ErrorCode::SubdivisionYearMismatch,
            &format!("subdivision.boundaries[{k}]"),
        );
        let mut dates = dates_in(e.hint.as_deref().unwrap());
        dates.retain(|d| d != entry);
        assert_eq!(dates, named, "{entry}: {e:?}");
    }
}

#[test]
fn a_table_subdivision_cannot_start_where_the_year_table_ends() {
    let mut d = table_years();
    d["subdivision"]["boundaries"] = json!(["2027-07-17", "2027-12-01"]);
    d["subdivision"]["quarters"] = json!([1]);
    assert_eq!(
        errors_of(&d),
        [
            (
                ErrorCode::SubdivisionYearMismatch,
                "subdivision.boundaries[0]".into()
            ),
            (
                ErrorCode::SubdivisionYearMismatch,
                "subdivision.boundaries[1]".into()
            ),
        ]
    );
}

/// Errors at the first and last fiscal years of the supported range, which
/// runs from 0001-01-02 to 9999-12-31 (spec/definition-v1.md). 0001-01-02 was
/// a Tuesday and 9999-12-31 a Friday.
#[test]
fn year_checks_reach_the_ends_of_the_supported_range() {
    // A stub period 1 that ends by 20 March is at least 11 days short of its
    // 13 weeks in every year, so the first fiscal year of the range is named.
    for (day, first) in [
        (1, ["0002-01-01", "0002-12-31"]),
        (2, ["0001-01-02", "0002-01-01"]),
    ] {
        let mut d = fixed_date(1, day, None, "sunday", &[3, 3, 3, 3], "start");
        d["subdivision"] = json!({
            "type": "week_pattern",
            "periods": [13, 13, 13, 13],
            "quarters": [1, 1, 1, 1],
            "stub": {"anchor": {"month": 3, "day": 20, "rule": "last"}, "absorb": "first_and_last"}
        });
        let e = error_at(&d, ErrorCode::StubOutOfBounds, "subdivision.stub");
        assert_eq!(dates_in(&e.message), first, "{}", e.message);
    }
    // Quarters that end in early December conflict with a year that ends in
    // early January, in every year, so the first and last years are listed.
    for (starts_on, month, day, first, last) in [
        ("tuesday", 1, json!(1), "0001-01-02", None),
        ("friday", 12, json!("last"), "", Some("9999-12-31")),
    ] {
        let d = json!({
            "spec_version": 1,
            "year": {"type": "week_based", "anchor": {"edge": "start", "month": month, "day": day, "rule": "first"}},
            "week": {"starts_on": starts_on, "numbering": "contains_start"},
            "subdivision": {"type": "anchored", "months": [3, 6, 9, 12], "anchor": {"day": 1, "rule": "first"}, "quarters": [1, 1, 1, 1]},
            "naming": naming("start")
        });
        let e = error_at(&d, ErrorCode::RuleConflict, "subdivision.anchor");
        let Some(Details::Conflicts(years)) = &e.details else {
            panic!("no years: {e:?}");
        };
        if !first.is_empty() {
            assert_eq!(years[0].start.to_string(), first);
        }
        if let Some(last) = last {
            assert_eq!(years[years.len() - 1].end_exclusive.to_string(), last);
        }
    }
}

/// Period 1 ends at the first anchor on or after the year's first day
/// (ADR-0033), even when that anchor is the day after it, and not at one
/// the day before. Both definitions conflict in every year, and the detail
/// that shows where the last period ends is checked. Weeks start on Monday;
/// 2019-01-07, 2019-10-14, 2023-01-02 and 2024-10-07 were Mondays, and
/// 2019-10-14 and 2024-10-07 the first Mondays on or after 8 October 2019 and
/// 1 October 2024.
#[test]
fn the_first_anchor_is_the_first_on_or_after_the_year_start() {
    for (year_day, sub_day, start, sub_end) in [
        // The year from 2019-01-07: 8 January is the next day, so the
        // anchors are 8 January to 8 October 2019.
        (1, 8, "2019-01-07", "2019-10-14"),
        // The year from 2023-01-02: 1 January 2023 is the day before, so the
        // anchors are 1 January to 1 October 2024.
        (2, 1, "2023-01-02", "2024-10-07"),
    ] {
        let d = json!({
            "spec_version": 1,
            "year": {"type": "week_based", "anchor": {"edge": "start", "month": 1, "day": year_day, "rule": "first"}},
            "week": {"starts_on": "monday", "numbering": "contains_start"},
            "subdivision": {"type": "anchored", "months": [1, 4, 7, 10], "anchor": {"day": sub_day, "rule": "first"}, "quarters": [1, 1, 1, 1]},
            "naming": naming("start")
        });
        let e = error_at(&d, ErrorCode::RuleConflict, "subdivision.anchor");
        let Some(Details::Conflicts(years)) = &e.details else {
            panic!("no years: {e:?}");
        };
        let year = years.iter().find(|y| y.start.to_string() == start).unwrap();
        assert_eq!(
            year.subdivision_end_exclusive
                .map(|d| d.to_string())
                .as_deref(),
            Some(sub_end),
            "{year:?}"
        );
    }
}

/// A change can fall on the first day of the table that the rule before it
/// lists, and one before that table is outside it; the hint gives the range
/// of boundaries, 2024-07-16 to 2027-07-17 for table_years.
#[test]
fn a_change_falls_inside_the_previous_rules_table() {
    let mut d = table_years();
    d["exceptions"] = json!({"history": [{
        "from": "2024-07-16",
        "year": {"type": "fixed_date", "start": {"month": 7, "day": 16}},
        "subdivision": {"type": "calendar_months", "month_start_day": 16, "quarters": [3, 3, 3, 3]}
    }]});
    cal(&d);
    d["exceptions"]["history"][0]["from"] = json!("2023-07-16");
    let e = error_at(
        &d,
        ErrorCode::ChangeNotOnBoundary,
        "exceptions.history[0].from",
    );
    let mut dates = dates_in(e.hint.as_deref().unwrap());
    dates.dedup();
    assert_eq!(
        dates.first().map(String::as_str),
        Some("2024-07-16"),
        "{e:?}"
    );
    assert_eq!(
        dates.last().map(String::as_str),
        Some("2027-07-17"),
        "{e:?}"
    );
}
