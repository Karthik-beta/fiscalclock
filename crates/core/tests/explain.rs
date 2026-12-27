// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `explain` states the facts of the rule it applies. Its wording is not API
//! and may change in any release, so each test checks only that a step names
//! the facts the definition gives: month and weekday names, which period
//! holds the extra week, and which field decides a period.

mod changes;
mod common;

use common::*;
use serde_json::{Value, json};

/// The year, quarter, period and week steps for `date`, as (rule, result).
fn steps(def: &Value, date: &str) -> Vec<(String, String)> {
    cal(def)
        .explain(d(date))
        .unwrap()
        .steps
        .into_iter()
        .map(|s| (s.rule, s.result))
        .collect()
}

fn has(text: &str, parts: &[&str]) -> bool {
    parts.iter().all(|p| text.contains(p))
}

#[test]
fn week_based_year_names_its_anchor_and_extra_week() {
    // NRF: the year ends on the Saturday nearest the last day of January,
    // weeks start on Sunday, and period 12 takes the 53rd week. Fiscal year
    // 2023 runs from 2023-01-29 to 2024-02-03 and has 53 weeks.
    let nrf = nrf();
    let s = steps(&nrf, "2024-02-03");
    assert!(
        has(
            &s[0].0,
            &["ends", "Saturday", "nearest", "last day of January"]
        ),
        "{s:?}"
    );
    assert!(has(&s[0].1, &["including the extra week"]), "{s:?}");
    assert!(has(&s[2].0, &["period 12", "plus the extra week"]), "{s:?}");
    assert!(has(&s[3].0, &["Sunday"]), "{s:?}");
    assert!(
        has(&s[3].1, &["the extra week"]) && !s[3].1.contains("including"),
        "{s:?}"
    );
    // Period 12 of fiscal year 2024, which has 52 weeks.
    let s = steps(&nrf, "2025-01-25");
    assert!(
        has(
            &s[2].0,
            &["period 12", "gains the extra week in a 53-week year"]
        ),
        "{s:?}"
    );
    // Period 1 holds no extra week.
    let s = steps(&nrf, "2024-02-10");
    assert!(!s[2].0.contains("extra"), "{s:?}");
}

#[test]
fn an_offset_is_named_only_when_it_is_not_zero() {
    let mut d = nrf();
    assert!(!steps(&d, "2024-06-01")[0].0.contains(" plus "));
    d["naming"]["schemes"]["fy"]["offset"] = json!(1);
    assert!(steps(&d, "2024-06-01")[0].0.contains(" plus 1"));
}

#[test]
fn calendar_month_periods_name_their_month() {
    // An April-to-March year in calendar months, weeks from Monday.
    let d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    let s = steps(&d, "2024-04-15");
    assert!(has(&s[0].0, &["starts", "1 April"]), "{s:?}");
    assert!(has(&s[2].0, &["period 1", "April"]), "{s:?}");
    assert!(has(&s[3].0, &["Monday"]), "{s:?}");
    let s = steps(&d, "2025-03-15");
    assert!(has(&s[2].0, &["period 12", "March"]), "{s:?}");
}

#[test]
fn a_short_month_policy_is_named() {
    for (policy, words) in [
        ("clamp", "last day"),
        ("next", "first day of the next month"),
    ] {
        let d = fixed_date(1, 31, Some(policy), "monday", &[3, 3, 3, 3], "start");
        let s = steps(&d, "2024-06-15");
        assert!(has(&s[0].0, &["31 January", words]), "{policy}: {s:?}");
    }
}

#[test]
fn stub_periods_name_the_stub_and_the_year_end() {
    // A calendar year in four periods of 13 weeks; weeks start on Sunday and
    // the first period ends on the Saturday nearest 1 April.
    let mut d = fixed_date(1, 1, None, "sunday", &[3, 3, 3, 3], "start");
    d["subdivision"] = json!({
        "type": "week_pattern",
        "periods": [13, 13, 13, 13],
        "quarters": [1, 1, 1, 1],
        "stub": {"anchor": {"month": 4, "day": 1, "rule": "nearest"}, "absorb": "first_and_last"}
    });
    let rule = |date: &str| steps(&d, date)[2].0.clone();
    assert!(
        has(&rule("2024-01-15"), &["period 1", "subdivision.stub"]),
        "{}",
        rule("2024-01-15")
    );
    assert!(
        has(&rule("2024-06-15"), &["period 2", "13 weeks"]),
        "{}",
        rule("2024-06-15")
    );
    let last = rule("2024-12-15");
    assert!(
        has(&last, &["period 4", "end of period 3", "last day"]),
        "{last}"
    );
}

/// The broadcast calendar: the year ends on the last Sunday of December and
/// each period on the last Sunday of its month; weeks start on Monday.
fn broadcast() -> (Value, Value) {
    let year = json!({"type": "week_based", "anchor": {"month": 12, "day": "last", "rule": "last", "edge": "end"}});
    let subdivision = json!({
        "type": "anchored",
        "months": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
        "anchor": {"day": "last", "rule": "last"},
        "quarters": [3, 3, 3, 3]
    });
    (year, subdivision)
}

fn anchored_period_rule(def: &Value, march: &str, january: &str) {
    let s = steps(def, march);
    assert!(
        has(
            &s[2].0,
            &[
                "period 3",
                "the day after period 2 ends",
                "last Sunday",
                "last day of March",
                "subdivision.anchor"
            ]
        ),
        "{s:?}"
    );
    let s = steps(def, january);
    assert!(
        has(
            &s[2].0,
            &["period 1", "the fiscal year's first day", "January"]
        ),
        "{s:?}"
    );
}

#[test]
fn anchored_periods_name_their_month_and_weekday() {
    let (year, subdivision) = broadcast();
    let def = json!({
        "spec_version": 1,
        "year": year,
        "week": {"starts_on": "monday", "numbering": "contains_start"},
        "subdivision": subdivision,
        "naming": naming("end")
    });
    anchored_period_rule(&def, "2025-03-15", "2025-01-10");
}

#[test]
fn anchored_periods_in_a_history_entry_use_that_entry() {
    // The same year in a week pattern until 2024-12-29, then anchored periods.
    let (year, subdivision) = broadcast();
    let base = json!({
        "spec_version": 1,
        "year": year,
        "week": {"starts_on": "monday", "numbering": "contains_start"},
        "subdivision": {"type": "week_pattern", "periods": P445, "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}},
        "naming": naming("end")
    });
    let def = changes::with_history(
        base,
        vec![json!({"from": "2024-12-30", "year": year, "subdivision": subdivision})],
    );
    anchored_period_rule(&def, "2025-03-15", "2025-01-10");
}

/// The definition of a committed conformance vector.
fn vector_definition(name: &str) -> Value {
    let path = format!(
        "{}/../../conformance/vectors/oracle/{name}.json",
        env!("CARGO_MANIFEST_DIR")
    );
    let v: Value = serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap();
    v["definition"].clone()
}

#[test]
fn table_subdivisions_name_the_listed_boundaries() {
    // The dates are inside each illustrative table (see the vectors' descriptions).
    for (name, date) in [
        ("table-year-table-subdivision", "2024-08-01"),
        ("table-fixed-date-erp-13-periods", "2023-02-01"),
        ("table-week-based", "2024-03-01"),
    ] {
        let s = steps(&vector_definition(name), date);
        assert!(has(&s[0].0, &["subdivision.boundaries"]), "{name}: {s:?}");
        assert!(has(&s[2].0, &["subdivision.boundaries"]), "{name}: {s:?}");
        assert!(
            has(&s[3].0, &["week 1 runs from the fiscal year's first day"]),
            "{name}: {s:?}"
        );
    }
    let s = steps(
        &vector_definition("table-year-table-subdivision"),
        "2024-08-01",
    );
    assert!(has(&s[0].0, &["year.boundaries"]), "{s:?}");
    let s = steps(&vector_definition("table-week-based"), "2024-03-01");
    assert!(
        has(&s[0].0, &["Saturday", "nearest", "last day of January"]),
        "{s:?}"
    );
    let s = steps(
        &vector_definition("table-fixed-date-erp-13-periods"),
        "2023-02-01",
    );
    assert!(has(&s[0].0, &["January"]), "{s:?}");
}

#[test]
fn week_based_year_by_its_start_names_the_first_weekday() {
    // The year starts on the first Monday on or after 15 April.
    let def = week_based(
        "monday",
        "start",
        4,
        json!(15),
        "first",
        &P454,
        &[3, 3, 3, 3],
        12,
        "start",
    );
    let s = steps(&def, "2025-06-01");
    assert!(
        has(&s[0].0, &["starts", "first", "Monday", "15 April"]),
        "{s:?}"
    );
}

#[test]
fn describe_states_each_rule() {
    let text = cal(&nrf()).describe();
    assert!(
        has(
            &text,
            &[
                "The fiscal year ends on the Saturday nearest the last day of January.",
                "12 periods of 4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5 and 4 weeks",
                "period 12 has one more week",
                "quarters have 3, 3, 3 and 3 periods",
                "Weeks start on Sunday",
                "calendar year of its first day",
                // Fiscal 2024 of the NRF calendar.
                "from 2024-02-04 to 2025-02-01, the year is \"FY2024\", its first quarter is \"Q1 FY2024\"",
            ]
        ),
        "{text}"
    );
    // It has one naming scheme and no special periods, so neither is mentioned.
    assert!(
        !text.contains("(the default)") && !text.contains("special periods"),
        "{text}"
    );

    let mut fixed = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    fixed["subdivision"]["special_periods"] = json!(4);
    let mut second = fixed["naming"]["schemes"]["fy"].clone();
    second["offset"] = json!(1);
    fixed["naming"]["schemes"]["other"] = second;
    let text = cal(&fixed).describe();
    assert!(
        has(
            &text,
            &[
                "starts on 1 April",
                "12 monthly periods",
                "4 special periods",
                "\"fy\" (the default)",
                "\"other\" numbers",
                "first day plus 1",
            ]
        ),
        "{text}"
    );

    for (name, parts) in [
        (
            "anchored-broadcast",
            vec!["the last Sunday on or before the last day of February"],
        ),
        (
            "table-year-table-subdivision",
            vec!["listed", "2024-07-16", "12 periods"],
        ),
        (
            "history-jul-to-apr-9-month-transition",
            vec![
                "Until 2024-06-30, the fiscal year starts on 1 July",
                "2024-07-01 to 2025-03-31 is one transition fiscal year of 9 monthly periods",
                "From 2025-04-01, the fiscal year starts on 1 April",
            ],
        ),
        (
            "history-fixed-to-week-based-week-pattern-transition",
            vec!["is one transition fiscal year of", "weeks, in quarters of"],
        ),
    ] {
        let text = cal(&vector_definition(name)).describe();
        assert!(has(&text, &parts), "{name}: {text}");
    }

    let mut stub = fixed_date(1, 1, None, "sunday", &[3, 3, 3, 3], "start");
    stub["subdivision"] = json!({
        "type": "week_pattern",
        "periods": [13, 13, 13, 13],
        "quarters": [1, 1, 1, 1],
        "stub": {"anchor": {"month": 4, "day": 1, "rule": "nearest"}, "absorb": "first_and_last"}
    });
    let text = cal(&stub).describe();
    assert!(
        has(
            &text,
            &[
                "period 1 ends on the Saturday nearest 1 April",
                "periods 1 and 4 absorb"
            ]
        ),
        "{text}"
    );
}
