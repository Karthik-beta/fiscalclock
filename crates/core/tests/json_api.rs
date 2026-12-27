// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
mod changes;
mod common;

use common::*;
use fiscalclock::{FiscalCalendar, json};
use serde_json::{Value, json};

fn call(def: &Value, op: &str, args: Value) -> String {
    json::call(&def.to_string(), op, &args.to_string())
}

fn err(def: &Value, op: &str, args: Value) -> (String, String) {
    let out: Value = serde_json::from_str(&call(def, op, args.clone())).unwrap();
    let errors = out["errors"]
        .as_array()
        .unwrap_or_else(|| panic!("{op} {args} succeeded: {out}"));
    assert_eq!(errors.len(), 1, "{out}");
    (
        errors[0]["code"].as_str().unwrap().to_string(),
        errors[0]["path"].as_str().unwrap().to_string(),
    )
}

fn assert_err(def: &Value, op: &str, args: Value, code: &str, path: &str) {
    assert_eq!(
        err(def, op, args.clone()),
        (code.to_string(), path.to_string()),
        "{op} {args}"
    );
}

#[test]
fn period_output_matches_the_api_example_byte_for_byte() {
    assert_eq!(
        call(
            &nrf(),
            "period",
            json!({"level": "quarter", "year": 2023, "index": 4})
        ),
        r#"{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true}"#
    );
}

#[test]
fn location_keys_are_in_documented_order() {
    let out = call(&nrf(), "locate", json!({"date": "2024-02-03"}));
    let tail = r#","day_of_year":371,"day_of_quarter":98,"day_of_period":35,"day_of_week":7}"#;
    assert!(
        out.starts_with(r#"{"date":"2024-02-03","year":{"level":"year","year":2023,"index":null,"#)
    );
    assert!(out.ends_with(tail), "{out}");
    let keys: Vec<usize> = ["\"year\":{", "\"quarter\":{", "\"period\":{", "\"week\":{"]
        .iter()
        .map(|k| out.find(k).unwrap())
        .collect();
    assert!(keys.windows(2).all(|w| w[0] < w[1]));
    assert!(!out.contains(' '));
}

#[test]
fn validate_returns_id_and_canonical_text() {
    let out: Value = serde_json::from_str(&json::validate(&nrf().to_string())).unwrap();
    let c = cal(&nrf());
    assert_eq!(out["ok"], json!(true));
    assert_eq!(out["calendar_id"], json!(c.calendar_id()));
    assert_eq!(out["canonical"], json!(c.canonical_json()));
    assert_eq!(
        call(&nrf(), "validate", json!({})),
        json::validate(&nrf().to_string())
    );
}

#[test]
fn call_json_equals_call() {
    let c = cal(&nrf());
    let args = json!({"date": "2023-06-15"}).to_string();
    assert_eq!(
        c.call_json("locate", &args),
        json::call(&nrf().to_string(), "locate", &args)
    );
}

#[test]
fn invalid_definition_surfaces_through_call() {
    let mut d = nrf();
    d["week"]["starts_on"] = json!("caturday");
    assert_err(
        &d,
        "locate",
        json!({"date": "2024-01-01"}),
        "INVALID_VALUE",
        "week.starts_on",
    );
}

#[test]
fn invalid_date() {
    for bad in [
        "2023-02-29",
        "2023-2-01",
        "2023-01-05T00:00:00",
        "2023-01-05Z",
        "20230105",
        "0000-06-15",
        " 2023-01-05",
    ] {
        assert_err(
            &nrf(),
            "locate",
            json!({"date": bad}),
            "INVALID_DATE",
            "date",
        );
    }
    assert_err(
        &nrf(),
        "dimension",
        json!({"start": "2024-01-01", "end_exclusive": "2024-13-01"}),
        "INVALID_DATE",
        "end_exclusive",
    );
}

#[test]
fn invalid_argument() {
    let n = nrf();
    assert_err(&n, "locate", json!({}), "INVALID_ARGUMENT", "date");
    assert_err(
        &n,
        "locate",
        json!({"date": 20240101}),
        "INVALID_ARGUMENT",
        "date",
    );
    assert_err(&n, "nonsense", json!({}), "INVALID_ARGUMENT", "op");
    assert_eq!(
        err_text(&n, "locate", "[1]"),
        ("INVALID_ARGUMENT".into(), String::new())
    );
    assert_eq!(
        err_text(&n, "locate", "{"),
        ("INVALID_ARGUMENT".into(), String::new())
    );
    assert_err(
        &n,
        "period",
        json!({"level": "month", "year": 2023, "index": 1}),
        "INVALID_ARGUMENT",
        "level",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "quarter", "year": 2023}),
        "INVALID_ARGUMENT",
        "index",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "year", "year": 2023, "index": 1}),
        "INVALID_ARGUMENT",
        "index",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "year", "year": "2023"}),
        "INVALID_ARGUMENT",
        "year",
    );
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "year", "year": 2023}, "n": 1.5}),
        "INVALID_ARGUMENT",
        "n",
    );
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "year", "year": 2023}}),
        "INVALID_ARGUMENT",
        "n",
    );
    assert_err(
        &n,
        "parent",
        json!({"period": {"level": "year", "year": 2023}}),
        "INVALID_ARGUMENT",
        "period",
    );
    assert_err(
        &n,
        "parent",
        json!({"period": "FY2023"}),
        "INVALID_ARGUMENT",
        "period",
    );
    assert_err(
        &n,
        "parent",
        json!({"period": {"level": "decade", "year": 2023}}),
        "INVALID_ARGUMENT",
        "period",
    );
    assert_err(
        &n,
        "years",
        json!({"from": 2025, "to": 2024}),
        "INVALID_ARGUMENT",
        "to",
    );
    assert_err(
        &n,
        "years",
        json!({"from": 1000, "to": 11000}),
        "INVALID_ARGUMENT",
        "to",
    );
    assert_err(
        &n,
        "format",
        json!({"period": {"level": "year", "year": 2023}, "scheme": 7}),
        "INVALID_ARGUMENT",
        "scheme",
    );
    assert_err(
        &n,
        "parse",
        json!({"label": 2023}),
        "INVALID_ARGUMENT",
        "label",
    );
    assert_err(
        &n,
        "dimension",
        json!({"start": "2024-01-02", "end_exclusive": "2024-01-01"}),
        "INVALID_ARGUMENT",
        "end_exclusive",
    );
    assert_err(
        &n,
        "dimension",
        json!({"start": "2000-01-01", "end_exclusive": "2400-01-02"}),
        "INVALID_ARGUMENT",
        "end_exclusive",
    );
}

fn err_text(def: &Value, op: &str, args: &str) -> (String, String) {
    let out: Value = serde_json::from_str(&json::call(&def.to_string(), op, args)).unwrap();
    (
        out["errors"][0]["code"].as_str().unwrap().into(),
        out["errors"][0]["path"].as_str().unwrap().into(),
    )
}

#[test]
fn out_of_range() {
    let n = nrf();
    assert_err(
        &n,
        "locate",
        json!({"date": "9999-12-31"}),
        "OUT_OF_RANGE",
        "date",
    );
    assert_err(
        &n,
        "locate",
        json!({"date": "0001-01-01"}),
        "OUT_OF_RANGE",
        "date",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "year", "year": 10000}),
        "OUT_OF_RANGE",
        "year",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "year", "year": 99999999999i64}),
        "OUT_OF_RANGE",
        "year",
    );
    // Integers of either sign, even beyond i64, are years out of range, not
    // arguments of the wrong type.
    for year in [json!(-1), json!(u64::MAX)] {
        assert_err(
            &n,
            "period",
            json!({"level": "year", "year": year}),
            "OUT_OF_RANGE",
            "year",
        );
    }
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "year", "year": 2023}, "n": 9000}),
        "OUT_OF_RANGE",
        "n",
    );
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "week", "year": 2023, "index": 1}, "n": i64::MAX}),
        "OUT_OF_RANGE",
        "n",
    );
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "quarter", "year": 2023, "index": 1}, "n": -9_000_000}),
        "OUT_OF_RANGE",
        "n",
    );
    assert_err(
        &n,
        "shift",
        json!({"period": {"level": "year", "year": 20000}, "n": 1}),
        "OUT_OF_RANGE",
        "period",
    );
    assert_err(
        &n,
        "years",
        json!({"from": 0, "to": 5}),
        "OUT_OF_RANGE",
        "from",
    );
    assert_err(
        &n,
        "years",
        json!({"from": 9990, "to": 9999}),
        "OUT_OF_RANGE",
        "to",
    );
    assert_err(
        &n,
        "parse",
        json!({"label": "FY0000"}),
        "OUT_OF_RANGE",
        "label",
    );
    assert_err(
        &n,
        "dimension",
        json!({"start": "0001-01-01", "end_exclusive": "0001-03-01"}),
        "OUT_OF_RANGE",
        "start",
    );
    assert_err(
        &n,
        "dimension_csv",
        json!({"start": "9998-06-01", "end_exclusive": "9999-12-31"}),
        "OUT_OF_RANGE",
        "end_exclusive",
    );
    let mut be = fixed_date(1, 1, None, "monday", &[3, 3, 3, 3], "start");
    be["naming"]["schemes"]["be"] =
        json!({"year_number": "start", "offset": 9000, "templates": {"year": "BE {yyyy}"}});
    assert_err(
        &be,
        "format",
        json!({"period": {"level": "year", "year": 2000}, "scheme": "be"}),
        "OUT_OF_RANGE",
        "period",
    );
    for n in [i64::MIN, i64::MAX] {
        assert_err(
            &be,
            "shift",
            json!({"period": {"level": "week", "year": 2000, "index": 1}, "n": n}),
            "OUT_OF_RANGE",
            "n",
        );
    }
}

#[test]
fn period_not_found() {
    let n = nrf();
    assert_err(
        &n,
        "period",
        json!({"level": "quarter", "year": 2023, "index": 5}),
        "PERIOD_NOT_FOUND",
        "index",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "week", "year": 2024, "index": 53}),
        "PERIOD_NOT_FOUND",
        "index",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "period", "year": 2023, "index": 0}),
        "PERIOD_NOT_FOUND",
        "index",
    );
    assert_err(
        &n,
        "period",
        json!({"level": "period", "year": 2023, "index": -3}),
        "PERIOD_NOT_FOUND",
        "index",
    );
    // A year takes no index, so even an impossible one is the wrong argument,
    // and an index that is not an integer has the wrong type at every level.
    for (level, index, code) in [
        ("year", json!(-1), "INVALID_ARGUMENT"),
        ("week", json!(1.5), "INVALID_ARGUMENT"),
        ("week", json!("1"), "INVALID_ARGUMENT"),
        ("week", json!(-1), "PERIOD_NOT_FOUND"),
    ] {
        assert_err(
            &n,
            "period",
            json!({"level": level, "year": 2023, "index": index}),
            code,
            "index",
        );
    }
    let missing = json!({"level": "week", "year": 2024, "index": 53});
    for (op, args) in [
        ("shift", json!({"period": missing, "n": 1})),
        ("parent", json!({"period": missing})),
        ("children", json!({"period": missing, "level": "week"})),
        ("format", json!({"period": missing})),
    ] {
        assert_err(&n, op, args, "PERIOD_NOT_FOUND", "period");
    }
}

#[test]
fn level_not_nested() {
    let f = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    assert_err(
        &f,
        "children",
        json!({"period": {"level": "quarter", "year": 2023, "index": 1}, "level": "week"}),
        "LEVEL_NOT_NESTED",
        "level",
    );
    assert_err(
        &f,
        "children",
        json!({"period": {"level": "period", "year": 2023, "index": 1}, "level": "week"}),
        "LEVEL_NOT_NESTED",
        "level",
    );
    assert_err(
        &nrf(),
        "children",
        json!({"period": {"level": "period", "year": 2023, "index": 1}, "level": "quarter"}),
        "LEVEL_NOT_NESTED",
        "level",
    );
    assert_err(
        &nrf(),
        "children",
        json!({"period": {"level": "week", "year": 2023, "index": 1}, "level": "week"}),
        "LEVEL_NOT_NESTED",
        "level",
    );
}

#[test]
fn scheme_not_found_and_template_missing() {
    let mut d = nrf();
    d["naming"]["schemes"]["fy"]["templates"] = json!({"year": "FY{yyyy}"});
    assert_err(
        &d,
        "format",
        json!({"period": {"level": "year", "year": 2023}, "scheme": "nope"}),
        "SCHEME_NOT_FOUND",
        "scheme",
    );
    assert_err(
        &d,
        "format",
        json!({"period": {"level": "week", "year": 2023, "index": 2}}),
        "TEMPLATE_MISSING",
        "period",
    );
    assert_eq!(
        call(
            &d,
            "format",
            json!({"period": {"level": "year", "year": 2023}, "scheme": null})
        ),
        r#"{"label":"FY2023","scheme":"fy"}"#
    );
}

#[test]
fn labels_not_recognised() {
    let n = nrf();
    for label in [
        "FY 2023",
        "fy2023",
        "FY2023 ",
        "Q01 FY2023",
        "Q5 FY2023",
        "W54 FY2023",
        "FY23",
    ] {
        assert_err(
            &n,
            "parse",
            json!({"label": label}),
            "LABEL_NOT_RECOGNISED",
            "label",
        );
    }
}

#[test]
fn parse_handles_a_template_with_many_placeholders() {
    // 252 characters; a template has at most 256.
    let repeats = 36;
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["naming"]["schemes"]["fy"]["templates"]["year"] = json!("{yyyy}-".repeat(repeats));
    let label = "2024-".repeat(repeats);
    let out: Value = serde_json::from_str(&call(&d, "parse", json!({"label": label}))).unwrap();
    assert_eq!(out["year"], 2024, "{out}");
    assert_err(
        &d,
        "parse",
        json!({"label": format!("{label}2024-")}),
        "LABEL_NOT_RECOGNISED",
        "label",
    );
}

#[test]
fn ambiguous_label_lists_candidates_in_order() {
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["naming"]["schemes"] = json!({
        "fy": {"year_number": "start", "templates": {"year": "{yyyy}-{yy_next}"}},
        "ay": {"year_number": "start", "offset": 1, "templates": {"year": "{yyyy}-{yy_next}"}}
    });
    let out: Value = serde_json::from_str(&call(&d, "parse", json!({"label": "2025-26"}))).unwrap();
    let e = &out["errors"][0];
    assert_eq!(e["code"], "AMBIGUOUS_LABEL");
    let cands = e["details"]["candidates"].as_array().unwrap();
    let summary: Vec<(i64, &str, &str)> = cands
        .iter()
        .map(|c| {
            (
                c["period"]["year"].as_i64().unwrap(),
                c["scheme"].as_str().unwrap(),
                c["level"].as_str().unwrap(),
            )
        })
        .collect();
    assert_eq!(summary, [(2024, "ay", "year"), (2025, "fy", "year")]);
    let text = call(&d, "parse", json!({"label": "2025-26"}));
    assert!(text.contains(r#""details":{"candidates":[{"period":{"level":"year","year":2024,"#));
}

#[test]
fn two_digit_years_resolve_through_the_pivot() {
    let mut d = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    d["naming"]["schemes"]["fy"] = json!({"year_number": "start", "century_pivot": 2069, "templates": {"year": "FY{yy}-{yy_next}", "quarter": "Q{q}/{yy}"}});
    let c = cal(&d);
    assert_eq!(c.parse("FY69-70").unwrap().year, 2069);
    assert_eq!(c.parse("FY70-71").unwrap().year, 1970);
    assert_eq!(c.parse("FY99-00").unwrap().year, 1999);
    assert!(c.parse("FY70-72").is_err());
    let q = c.parse("Q12/23").unwrap_err();
    assert_eq!(q.code, fiscalclock::ErrorCode::LabelNotRecognised);
    assert_eq!(c.parse("Q3/23").unwrap().index, Some(3));
}

#[test]
fn dimension_rows_and_csv() {
    let mut d = nrf();
    d["naming"]["schemes"]["alt"] = json!({"year_number": "start", "templates": {"year": "Retail, {yyyy}", "week": "\"W\"{ww}-{yyyy}"}});
    let c = cal(&d);
    let csv = c.call_json(
        "dimension_csv",
        &json!({"start": "2024-02-03", "end_exclusive": "2024-02-05"}).to_string(),
    );
    let text: String = serde_json::from_str(&csv).unwrap();
    let lines: Vec<&str> = text.split('\n').collect();
    // 2024-02-03 ends NRF FY2023, a 53-week year: period 3 of Q4, week 14 of
    // the quarter and 5 of the period. FY2023 is the 2023rd supported year
    // (the first starts 0001-02-04), so 2022 earlier years have 8088 quarters
    // and 24264 periods; 105502 earlier weeks is 2022 * 52 plus 358 extra weeks.
    assert_eq!(
        lines[0],
        "date,calendar_id,fiscal_year,quarter,period,week,day_of_year,day_of_quarter,day_of_period,day_of_week,year_start,year_last_day,quarter_start,quarter_last_day,period_start,period_last_day,week_start,week_last_day,year_has_extra_week,period_has_extra_week,week_is_extra_week,period_of_quarter,week_of_quarter,week_of_period,year_seq,quarter_seq,period_seq,week_seq,days_in_year,days_in_quarter,days_in_period,weeks_in_year,label_alt_year,label_alt_week,label_fy_year,label_fy_quarter,label_fy_period,label_fy_week"
    );
    assert_eq!(
        lines[1],
        format!(
            "2024-02-03,{},2023,4,12,53,371,98,35,7,2023-01-29,2024-02-03,2023-10-29,2024-02-03,2023-12-31,2024-02-03,2024-01-28,2024-02-03,true,true,true,3,14,5,2023,8092,24276,105555,371,98,35,53,\"Retail, 2023\",\"\"\"W\"\"53-2023\",FY2023,Q4 FY2023,P12 FY2023,W53 FY2023",
            c.calendar_id()
        )
    );
    assert!(lines[2].starts_with("2024-02-04,"));
    assert_eq!(lines.len(), 4);
    assert_eq!(lines[3], "");

    let rows: Value = serde_json::from_str(&c.call_json(
        "dimension",
        &json!({"start": "2024-02-03", "end_exclusive": "2024-02-05"}).to_string(),
    ))
    .unwrap();
    assert_eq!(rows.as_array().unwrap().len(), 2);
    assert_eq!(rows[1]["fiscal_year"], 2024);
    assert_eq!(rows[1]["label_alt_week"], "\"W\"01-2024");
    assert_eq!(
        c.call_json(
            "dimension",
            &json!({"start": "2024-02-03", "end_exclusive": "2024-02-03"}).to_string()
        ),
        "[]"
    );
}

#[test]
fn explain_has_one_step_per_level() {
    let c = cal(&nrf());
    let out: Value =
        serde_json::from_str(&c.call_json("explain", r#"{"date":"2024-02-03"}"#)).unwrap();
    assert_eq!(out["date"], "2024-02-03");
    assert_eq!(out["calendar_id"], c.calendar_id());
    let steps = out["steps"].as_array().unwrap();
    let levels: Vec<&str> = steps.iter().map(|s| s["level"].as_str().unwrap()).collect();
    assert_eq!(levels, ["year", "quarter", "period", "week"]);
    for step in steps {
        assert_eq!(step.as_object().unwrap().len(), 3, "{step}");
        for key in ["rule", "result"] {
            assert!(!step[key].as_str().unwrap().is_empty(), "{step}");
        }
    }
    // The wording is not API; the year step names the year's dates.
    let year = steps[0]["result"].as_str().unwrap();
    assert!(
        year.contains("2023-01-29") && year.contains("2024-02-03"),
        "{year}"
    );
}

#[test]
fn check_output_and_row_limit() {
    let row = json!({"level": "quarter", "year": 2023, "index": 4, "start": "2023-10-29", "end": "2024-02-03"});
    let nope = json!({"label": "nope", "start": "2023-10-29", "end": "2024-02-03"});
    assert_eq!(
        call(
            &nrf(),
            "check",
            json!({"ends": "inclusive", "rows": [row, nope]})
        ),
        r#"{"rows":[{"status":"match","period":{"level":"quarter","year":2023,"index":4,"start":"2023-10-29","end_exclusive":"2024-02-04","last_day":"2024-02-03","days":98,"weeks":14,"has_extra_week":true},"code":null,"candidates":[]},{"status":"unknown","period":null,"code":"LABEL_NOT_RECOGNISED","candidates":[]}],"counts":{"match":1,"mismatch":0,"unknown":1,"ambiguous":0}}"#
    );
    let most = call_ok(
        &nrf(),
        "check",
        json!({"ends": "inclusive", "rows": vec![&row; 10_000]}),
    );
    assert_eq!(most["counts"]["match"], 10_000);
    assert_err(
        &nrf(),
        "check",
        json!({"ends": "inclusive", "rows": vec![&row; 10_001]}),
        "INVALID_ARGUMENT",
        "rows",
    );
}

#[test]
fn check_returns_at_most_100_000_candidates() {
    // Eight schemes that each read "2020-01" at four levels: 32 candidates a
    // row, so 3,125 rows have exactly 100,000.
    let mut def = fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start");
    let templates = json!({"year": "{yyyy}-01", "quarter": "{yyyy}-0{q}", "period": "{yyyy}-{pp}", "week": "{yyyy}-{ww}"});
    let schemes: serde_json::Map<String, Value> = (0..8)
        .map(|i| {
            let scheme = json!({"year_number": "start", "offset": i, "templates": templates});
            (format!("s{i}"), scheme)
        })
        .collect();
    def["naming"] = json!({"default": "s0", "schemes": schemes});
    let row = json!({"label": "2020-01", "start": "2020-04-01", "end": "2021-03-31"});
    let args = |n: usize| json!({"ends": "inclusive", "rows": vec![&row; n]});
    let most = call_ok(&def, "check", args(3_125));
    assert_eq!(most["counts"]["ambiguous"], 3_125);
    assert_eq!(most["rows"][0]["candidates"].as_array().unwrap().len(), 32);
    assert_err(&def, "check", args(3_126), "INVALID_ARGUMENT", "rows");
}

#[test]
fn any_input_returns_json_and_never_panics() {
    let defs = [
        nrf().to_string(),
        fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start").to_string(),
        "{".into(),
        "[]".into(),
        "null".into(),
    ];
    let ops = [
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
        "explain",
        "",
    ];
    let args = [
        "{}",
        "",
        "null",
        r#"{"date":"2024-02-29","level":"week","year":2024,"index":1,"period":{"level":"week","year":2024,"index":1},"n":-5,"from":2020,"to":2021,"label":"W01 FY2024","start":"2024-01-01","end_exclusive":"2024-01-08","scheme":"fy"}"#,
        r#"{"period":{"level":"year","year":-2147483648},"n":-9223372036854775808,"date":"9999-12-31"}"#,
        r#"{"period":{"level":"week","year":2024,"index":1},"n":-9223372036854775808}"#,
    ];
    for d in &defs {
        for op in ops {
            for a in args {
                let out = json::call(d, op, a);
                let v: Value = serde_json::from_str(&out).unwrap();
                assert!(v.is_object() || v.is_array() || v.is_string(), "{op} {a}");
            }
        }
    }
    assert!(FiscalCalendar::from_json(&defs[0]).is_ok());
}

#[test]
fn duplicate_keys_are_rejected_not_resolved() {
    let text = nrf().to_string();
    let doubled = text.replacen("{", r#"{"spec_version":1,"#, 1);
    let out: Value = serde_json::from_str(&json::validate(&doubled)).unwrap();
    assert_eq!(out["errors"][0]["code"], "INVALID_JSON", "{out}");
    assert_eq!(out["errors"][0]["path"], "", "{out}");

    let out: Value = serde_json::from_str(&json::call(
        &text,
        "locate",
        r#"{"date":"2024-02-03","date":"2024-02-04"}"#,
    ))
    .unwrap();
    assert_eq!(out["errors"][0]["code"], "INVALID_ARGUMENT", "{out}");
    assert_eq!(out["errors"][0]["path"], "", "{out}");

    let nested = text.replacen(r#""week":{"#, r#""week":{"starts_on":"monday","#, 1);
    assert_ne!(nested, text);
    let out: Value = serde_json::from_str(&json::validate(&nested)).unwrap();
    assert_eq!(out["errors"][0]["code"], "INVALID_JSON", "{out}");
}

// ---- Calendars whose rule changes (0.2.0) ----

/// The JSON result of a call that must succeed.
fn call_ok(def: &Value, op: &str, args: Value) -> Value {
    let out: Value = serde_json::from_str(&call(def, op, args.clone())).unwrap();
    assert!(out.get("errors").is_none(), "{op} {args}: {out}");
    out
}

fn coords(p: &Value) -> (i64, Option<i64>, String) {
    (
        p["year"].as_i64().unwrap(),
        p["index"].as_i64(),
        p["start"].as_str().unwrap().to_string(),
    )
}

fn shifted(
    def: &Value,
    level: &str,
    year: i32,
    index: Option<u32>,
    n: i64,
) -> (i64, Option<i64>, String) {
    coords(&call_ok(
        def,
        "shift",
        json!({"period": {"level": level, "year": year, "index": index}, "n": n}),
    ))
}

#[test]
fn shift_walks_the_sequence_of_years_across_a_change_and_a_skipped_number() {
    // Siemens (see `changes`): 2023 (October to September), 2024 (the
    // eighteen-month transition, six quarters), then 2026 (April to March).
    let s = changes::siemens();
    let y = |n: i64| shifted(&s, "year", 2023, None, n);
    assert_eq!(y(1), (2024, None, "2024-10-01".into()));
    assert_eq!(y(2), (2026, None, "2026-04-01".into()));
    assert_eq!(
        shifted(&s, "year", 2026, None, -2),
        (2023, None, "2023-10-01".into())
    );

    let q = |n: i64| shifted(&s, "quarter", 2023, Some(4), n);
    assert_eq!(q(1), (2024, Some(1), "2024-10-01".into()));
    assert_eq!(q(6), (2024, Some(6), "2026-01-01".into()));
    assert_eq!(q(7), (2026, Some(1), "2026-04-01".into()));
    assert_eq!(
        shifted(&s, "quarter", 2026, Some(1), -7),
        (2023, Some(4), "2024-07-01".into())
    );

    assert_eq!(
        shifted(&s, "period", 2023, Some(12), 19),
        (2026, Some(1), "2026-04-01".into())
    );
    assert_eq!(
        shifted(&s, "period", 2026, Some(1), -19),
        (2023, Some(12), "2024-09-01".into())
    );

    // Weeks start on Monday. FY 2023-24's last week is Monday 30 September
    // 2024 alone; the transition's first week runs Tuesday 1 to Sunday 6
    // October 2024.
    let last = call_ok(&s, "locate", json!({"date": "2024-09-30"}))["week"].clone();
    let first = call_ok(&s, "locate", json!({"date": "2024-10-01"}))["week"].clone();
    assert_eq!(
        (last["days"].as_i64(), first["days"].as_i64()),
        (Some(1), Some(6))
    );
    assert_eq!(call_ok(&s, "shift", json!({"period": last, "n": 1})), first);
    assert_eq!(
        call_ok(&s, "shift", json!({"period": first, "n": -1})),
        last
    );
}

#[test]
fn shift_there_and_back_returns_the_same_period() {
    for (name, def) in changes::all() {
        for (level, index) in [("quarter", 1), ("period", 2), ("week", 3)] {
            let start = call_ok(
                &def,
                "period",
                json!({"level": level, "year": 2020, "index": index}),
            );
            for n in [1i64, 7, 13, 40, 53, 120, 600] {
                let there = call_ok(&def, "shift", json!({"period": start, "n": n}));
                let back = call_ok(&def, "shift", json!({"period": there, "n": -n}));
                assert_eq!(back, start, "{name} {level} {n}");
            }
        }
    }
}

#[test]
fn shift_fails_fast_outside_the_range() {
    for (_, def) in changes::all() {
        for (level, index) in [
            ("year", None),
            ("quarter", Some(1)),
            ("period", Some(1)),
            ("week", Some(1)),
        ] {
            for n in [
                i64::MAX,
                i64::MIN,
                1_000_000_000_000,
                -1_000_000_000_000,
                10_000_000,
            ] {
                assert_err(
                    &def,
                    "shift",
                    json!({"period": {"level": level, "year": 2024, "index": index}, "n": n}),
                    "OUT_OF_RANGE",
                    "n",
                );
            }
        }
    }
}

#[test]
fn a_skipped_year_number_is_not_found_but_not_out_of_range() {
    let s = changes::siemens();
    for (level, index) in [
        ("year", None),
        ("quarter", Some(1)),
        ("period", Some(1)),
        ("week", Some(1)),
    ] {
        assert_err(
            &s,
            "period",
            json!({"level": level, "year": 2025, "index": index}),
            "PERIOD_NOT_FOUND",
            "year",
        );
        let p = json!({"level": level, "year": 2025, "index": index});
        assert_err(
            &s,
            "shift",
            json!({"period": p, "n": 1}),
            "PERIOD_NOT_FOUND",
            "period",
        );
        assert_err(
            &s,
            "parent",
            json!({"period": p}),
            "PERIOD_NOT_FOUND",
            "period",
        );
        assert_err(
            &s,
            "format",
            json!({"period": p}),
            "PERIOD_NOT_FOUND",
            "period",
        );
        assert_err(
            &s,
            "children",
            json!({"period": p, "level": "week"}),
            "PERIOD_NOT_FOUND",
            "period",
        );
    }
    let numbers = |from: i32, to: i32| -> Vec<i64> {
        call_ok(&s, "years", json!({"from": from, "to": to}))
            .as_array()
            .unwrap()
            .iter()
            .map(|y| y["year"].as_i64().unwrap())
            .collect()
    };
    assert_eq!(numbers(2023, 2026), [2023, 2024, 2026]);
    assert_eq!(numbers(2025, 2025), Vec::<i64>::new());
    assert_eq!(numbers(2025, 2026), [2026]);
    assert_eq!(numbers(2024, 2025), [2024]);
    // The bounds are still the first and last supported numbers.
    assert_err(
        &s,
        "years",
        json!({"from": 0, "to": 3}),
        "OUT_OF_RANGE",
        "from",
    );
    assert_err(
        &s,
        "years",
        json!({"from": 9990, "to": 10_001}),
        "OUT_OF_RANGE",
        "to",
    );
    assert_err(
        &s,
        "years",
        json!({"from": 2000, "to": 12_000}),
        "INVALID_ARGUMENT",
        "to",
    );
}

#[test]
fn parse_checks_yy_end_and_skips_skipped_numbers() {
    let s = changes::siemens();
    let p = call_ok(&s, "parse", json!({"label": "FY 2024-26"}));
    assert_eq!(coords(&p), (2024, None, "2024-10-01".into()));
    let q = call_ok(&s, "parse", json!({"label": "Q6 FY 2024-26"}));
    assert_eq!(coords(&q), (2024, Some(6), "2026-01-01".into()));
    for label in ["FY 2024-25", "FY 2025-26", "Q1 FY 2025-26", "Q5 FY 2023-24"] {
        assert_err(
            &s,
            "parse",
            json!({"label": label}),
            "LABEL_NOT_RECOGNISED",
            "label",
        );
    }
    assert_err(
        &s,
        "parse",
        json!({"label": "FY 9999-00"}),
        "OUT_OF_RANGE",
        "label",
    );
}

/// Two schemes with the same year template: `a` without an offset and `b`
/// with an offset of 8000, so that a label names an in-range number under
/// `a` and an out-of-range one under `b`.
fn schemes_a_and_b(mut def: Value, templates: Value) -> Value {
    def["naming"] = json!({"default": "a", "schemes": {
        "a": {"year_number": "start", "templates": templates},
        "b": {"year_number": "start", "offset": 8000, "templates": templates}
    }});
    def
}

#[test]
fn parse_is_out_of_range_only_when_no_match_is_in_range() {
    // Siemens' dates (see `changes`) numbered by start year, so that no
    // fiscal year has the number 2025 under `a`. Under `b`, "FY2025" names
    // 2025 - 8000, below the first supported number.
    let s = schemes_a_and_b(
        changes::with_history(
            changes::fixed(10, "start", "FY{yyyy}"),
            vec![changes::entry(
                "2026-04-01",
                4,
                Some(("2024-10-01", &[3, 3, 3, 3, 3, 3])),
            )],
        ),
        json!({"year": "FY{yyyy}"}),
    );
    let parsed = |label: &str| coords(&call_ok(&s, "parse", json!({"label": label})));
    assert_eq!(parsed("FY2024"), (2024, None, "2024-10-01".into()));
    assert_eq!(parsed("FY2026"), (2026, None, "2026-04-01".into()));
    // A skipped number is in range, so the out-of-range match under `b` does
    // not make the label OUT_OF_RANGE.
    assert_err(
        &s,
        "parse",
        json!({"label": "FY2025"}),
        "LABEL_NOT_RECOGNISED",
        "label",
    );
    // Year 0 is below the first supported number under both schemes.
    assert_err(
        &s,
        "parse",
        json!({"label": "FY0000"}),
        "OUT_OF_RANGE",
        "label",
    );

    // An in-range match that fails its index check, next to an out-of-range
    // match: fiscalclock 0.1.0 returned OUT_OF_RANGE here.
    let plain = schemes_a_and_b(
        fixed_date(4, 1, None, "monday", &[3, 3, 3, 3], "start"),
        json!({"year": "FY{yyyy}", "quarter": "Q{q} FY{yyyy}"}),
    );
    assert_err(
        &plain,
        "parse",
        json!({"label": "Q5 FY2025"}),
        "LABEL_NOT_RECOGNISED",
        "label",
    );
    assert_eq!(
        coords(&call_ok(&plain, "parse", json!({"label": "Q4 FY2025"}))),
        (2025, Some(4), "2026-01-01".into())
    );
}

#[test]
fn index_100_or_more_is_written_in_full_and_not_parsed() {
    // A 123-month transition from 1 January 2000 to 31 March 2010.
    let mut def = changes::fixed(1, "start", "FY{yyyy}");
    def["exceptions"] =
        json!({"history": [changes::entry("2010-04-01", 4, Some(("2000-01-01", &[3; 41])))]});
    let p = call_ok(
        &def,
        "period",
        json!({"level": "period", "year": 2000, "index": 105}),
    );
    assert_eq!(p["start"], "2008-09-01");
    let label = call_ok(&def, "format", json!({"period": p}));
    assert_eq!(label["label"], "P105 FY2000");
    assert_err(
        &def,
        "parse",
        json!({"label": "P105 FY2000"}),
        "LABEL_NOT_RECOGNISED",
        "label",
    );
    assert_eq!(
        call_ok(&def, "parse", json!({"label": "P99 FY2000"}))["index"],
        99
    );
}

/// Every operation agrees with `locate` for each day around the changes.
#[test]
fn locate_nests_and_every_operation_answers_around_the_changes() {
    for (name, def) in changes::all() {
        let c = cal(&def);
        let mut date = d("2021-12-01");
        while date < d("2027-06-01") {
            let l = c.locate(date).unwrap();
            for p in [&l.year, &l.quarter, &l.period, &l.week] {
                assert!(
                    p.start <= date && date < p.end_exclusive,
                    "{name} {date} {p:?}"
                );
                assert_eq!(
                    c.period(p.level, p.year, p.index).unwrap(),
                    *p,
                    "{name} {date}"
                );
            }
            assert_eq!(c.parent(&l.period).unwrap(), l.quarter, "{name} {date}");
            assert_eq!(c.parent(&l.quarter).unwrap(), l.year, "{name} {date}");
            let week_parent = c.parent(&l.week).unwrap();
            assert!(
                week_parent == l.period || week_parent == l.year,
                "{name} {date}"
            );
            assert!(
                c.children(&l.year, fiscalclock::Level::Week)
                    .unwrap()
                    .contains(&l.week)
            );
            let label = c.format(&l.period, None).unwrap();
            assert_eq!(c.parse(&label).unwrap(), l.period, "{name} {label}");
            assert_eq!(c.explain(date).unwrap().steps.len(), 4);
            date = date.checked_add_days(1).unwrap();
        }
        let rows = c.dimension(d("2022-01-01"), d("2027-01-01")).unwrap();
        assert!(
            rows.iter().all(|r| r.labels.iter().all(Option::is_some)),
            "{name}"
        );
    }
}

#[test]
fn no_operation_panics_on_calendars_whose_rule_changes() {
    let ops = [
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
        "explain",
    ];
    for (_, def) in changes::all() {
        let text = def.to_string();
        let c = FiscalCalendar::from_json(&text).unwrap();
        for year in [
            0,
            1,
            2,
            1000,
            2021,
            2022,
            2023,
            2024,
            2025,
            2026,
            2027,
            9998,
            9999,
            10_000,
            i32::MIN,
            i32::MAX,
        ] {
            for (level, index) in [
                ("year", Value::Null),
                ("quarter", json!(0)),
                ("quarter", json!(6)),
                ("quarter", json!(7)),
                ("period", json!(18)),
                ("period", json!(19)),
                ("week", json!(1)),
                ("week", json!(80)),
                ("week", json!(4_294_967_295u64)),
            ] {
                let p = json!({"level": level, "year": year, "index": index});
                for n in [0i64, 1, -1, 5, -5, 80, -80, i64::MAX, i64::MIN] {
                    for op in ops {
                        let args = json!({
                            "date": "2024-10-01", "level": level, "year": year, "index": index,
                            "period": p, "n": n, "from": year, "to": year.saturating_add(3),
                            "label": format!("FY {year}-26"), "start": "2024-09-25",
                            "end_exclusive": "2024-10-10",
                        });
                        let out = c.call_json(op, &args.to_string());
                        assert!(serde_json::from_str::<Value>(&out).is_ok(), "{op} {args}");
                    }
                }
            }
        }
    }
}

#[test]
fn yy_end_follows_the_last_day_when_the_scheme_has_an_offset() {
    // Siemens (see `changes`) with offset 1: the transition is numbered 2025
    // and ends on 31 March 2026.
    let mut s = changes::siemens();
    s["naming"]["schemes"]["fy"]["offset"] = json!(1);
    let label = |year: i32| -> String {
        let p = call_ok(&s, "period", json!({"level": "year", "year": year}));
        let label = call_ok(&s, "format", json!({"period": p}))["label"]
            .as_str()
            .unwrap()
            .to_string();
        assert_eq!(call_ok(&s, "parse", json!({"label": label})), p, "{label}");
        label
    };
    assert_eq!(
        [label(2024), label(2025), label(2027)],
        ["FY 2024-24", "FY 2025-26", "FY 2027-27"]
    );
    assert_eq!(
        coords(&call_ok(&s, "parse", json!({"label": "FY 2025-26"}))),
        (2025, None, "2024-10-01".into())
    );
}

#[test]
fn three_history_entries_follow_one_another() {
    // Illustrative: January to December years; a 15-month transition from
    // 1 January 2010 to April to March years from 1 April 2011; a 15-month
    // transition from 1 April 2016 to July to June years from 1 July 2017;
    // and from 1 July 2020 the same July to June years in three quarters.
    let mut def = changes::with_history(
        changes::fixed(1, "start", "FY{yyyy}"),
        vec![
            changes::entry("2011-04-01", 4, Some(("2010-01-01", &[3; 5]))),
            changes::entry("2017-07-01", 7, Some(("2016-04-01", &[3; 5]))),
            changes::entry("2020-07-01", 7, None),
        ],
    );
    def["exceptions"]["history"][2]["subdivision"]["quarters"] = json!([4, 4, 4]);
    let years: Vec<_> = call_ok(&def, "years", json!({"from": 2008, "to": 2022}))
        .as_array()
        .unwrap()
        .iter()
        .map(coords)
        .collect();
    let want = [
        (2008, "2008-01-01"),
        (2009, "2009-01-01"),
        (2010, "2010-01-01"),
        (2011, "2011-04-01"),
        (2012, "2012-04-01"),
        (2013, "2013-04-01"),
        (2014, "2014-04-01"),
        (2015, "2015-04-01"),
        (2016, "2016-04-01"),
        (2017, "2017-07-01"),
        (2018, "2018-07-01"),
        (2019, "2019-07-01"),
        (2020, "2020-07-01"),
        (2021, "2021-07-01"),
        (2022, "2022-07-01"),
    ];
    assert_eq!(
        years,
        want.map(|(n, start)| (n, None, start.to_string())).to_vec()
    );
    let quarters = |year: i32| {
        call_ok(
            &def,
            "children",
            json!({"period": {"level": "year", "year": year}, "level": "quarter"}),
        )
        .as_array()
        .unwrap()
        .len()
    };
    assert_eq!(
        [2009, 2010, 2015, 2016, 2019, 2020].map(quarters),
        [4, 5, 4, 5, 4, 3]
    );
    let q = call_ok(&def, "locate", json!({"date": "2020-11-01"}))["quarter"].clone();
    assert_eq!(coords(&q), (2020, Some(2), "2020-11-01".into()));
}

/// January to December years numbered by `year_number`, then one history entry.
fn january_years_then(year_number: &str, entry: Value) -> Value {
    changes::with_history(changes::fixed(1, year_number, "FY{yyyy}"), vec![entry])
}

#[test]
fn a_change_on_the_first_allowed_date_leaves_regime_0_without_a_year() {
    // 0001-01-01 is before 0001-01-02, so regime 0's only year before the
    // change is outside the supported range.
    let mut def = january_years_then("start", changes::entry("0002-01-01", 1, None));
    def["exceptions"]["history"][0]["subdivision"]["quarters"] = json!([4, 4, 4]);
    let first = call_ok(&def, "period", json!({"level": "year", "year": 2}));
    assert_eq!(coords(&first), (2, None, "0002-01-01".into()));
    let quarters = call_ok(
        &def,
        "children",
        json!({"period": first, "level": "quarter"}),
    );
    assert_eq!(quarters.as_array().unwrap().len(), 3);
    assert_err(
        &def,
        "period",
        json!({"level": "year", "year": 1}),
        "OUT_OF_RANGE",
        "year",
    );
    assert_err(
        &def,
        "years",
        json!({"from": 1, "to": 3}),
        "OUT_OF_RANGE",
        "from",
    );
    assert_err(
        &def,
        "locate",
        json!({"date": "0001-12-31"}),
        "OUT_OF_RANGE",
        "date",
    );

    // A transition from the first allowed date is the first supported year.
    // Numbered by "end": 2 for the transition, 3 for April 0002 to March 0003.
    let def = january_years_then(
        "end",
        changes::entry("0002-04-01", 4, Some(("0002-01-01", &[3]))),
    );
    let years = call_ok(&def, "years", json!({"from": 2, "to": 3}));
    let years: Vec<_> = years.as_array().unwrap().iter().map(coords).collect();
    assert_eq!(
        years,
        [
            (2, None, "0002-01-01".into()),
            (3, None, "0002-04-01".into())
        ]
    );
    assert_err(
        &def,
        "period",
        json!({"level": "year", "year": 1}),
        "OUT_OF_RANGE",
        "year",
    );
    assert_err(
        &def,
        "years",
        json!({"from": 1, "to": 2}),
        "OUT_OF_RANGE",
        "from",
    );
    assert_err(
        &def,
        "shift",
        json!({"period": {"level": "year", "year": 2}, "n": -1}),
        "OUT_OF_RANGE",
        "n",
    );
}

#[test]
fn a_change_on_the_last_allowed_date_can_leave_the_last_regime_without_a_year() {
    // 1 January 9998 and 31 December 9998 are Thursdays, 52 weeks apart. The
    // new rule's years start on the first Thursday on or after 31 December,
    // so its first year runs from 9998-12-31 to 10000-01-05, past 9999-12-30,
    // and the week_pattern transition of 9998 is the last supported year.
    let mut def = january_years_then(
        "start",
        json!({
            "from": "9998-12-31",
            "transition": {"start": "9998-01-01", "subdivision": {
                "type": "week_pattern", "periods": [13, 13, 13, 13], "quarters": [1, 1, 1, 1]}},
            "year": {"type": "week_based", "anchor": {"edge": "start", "month": 12, "day": "last", "rule": "first"}},
            "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4],
                            "quarters": [3, 3, 3, 3], "extra_week": {"period": 12}}
        }),
    );
    def["week"]["starts_on"] = json!("thursday");
    let last = call_ok(&def, "period", json!({"level": "year", "year": 9998}));
    assert_eq!(
        (
            last["start"].as_str(),
            last["last_day"].as_str(),
            last["weeks"].as_i64()
        ),
        (Some("9998-01-01"), Some("9998-12-30"), Some(52))
    );
    assert_err(
        &def,
        "period",
        json!({"level": "year", "year": 9999}),
        "OUT_OF_RANGE",
        "year",
    );
    assert_err(
        &def,
        "years",
        json!({"from": 9997, "to": 9999}),
        "OUT_OF_RANGE",
        "to",
    );
    let years = call_ok(&def, "years", json!({"from": 9997, "to": 9998}));
    assert_eq!(years.as_array().unwrap().len(), 2);
    assert_err(
        &def,
        "locate",
        json!({"date": "9998-12-31"}),
        "OUT_OF_RANGE",
        "date",
    );
    assert_err(
        &def,
        "shift",
        json!({"period": {"level": "year", "year": 9998}, "n": 1}),
        "OUT_OF_RANGE",
        "n",
    );

    // Without a transition, a change on 9998-12-31 between two rules whose
    // years start on 31 December leaves the new rule one supported year,
    // 9998-12-31 to 9999-12-30.
    let mut base = changes::fixed(12, "start", "FY{yyyy}");
    base["year"]["start"]["day"] = json!(31);
    base["year"]["short_month"] = json!("clamp");
    base["subdivision"]["month_start_day"] = json!(31);
    let mut entry = changes::entry("9998-12-31", 12, None);
    entry["year"] = base["year"].clone();
    entry["subdivision"] = base["subdivision"].clone();
    entry["subdivision"]["quarters"] = json!([4, 4, 4]);
    let def = changes::with_history(base, vec![entry]);
    let last = call_ok(&def, "period", json!({"level": "year", "year": 9998}));
    assert_eq!(
        (last["start"].as_str(), last["last_day"].as_str()),
        (Some("9998-12-31"), Some("9999-12-30"))
    );
    let quarters = call_ok(
        &def,
        "children",
        json!({"period": last, "level": "quarter"}),
    );
    assert_eq!(quarters.as_array().unwrap().len(), 3);
    assert_err(
        &def,
        "years",
        json!({"from": 9998, "to": 9999}),
        "OUT_OF_RANGE",
        "to",
    );
}

#[test]
fn a_negative_week_index_is_named_in_the_message() {
    let out: Value = serde_json::from_str(&call(
        &nrf(),
        "period",
        json!({"level": "week", "year": 2023, "index": -1}),
    ))
    .unwrap();
    let message = out["errors"][0]["message"].as_str().unwrap();
    assert!(message.contains("-1"), "{message}");
}

#[test]
fn timestamp_rejected_names_its_code_and_path() {
    let out: Value = serde_json::from_str(&json::timestamp_rejected("date")).unwrap();
    let errors = out["errors"].as_array().unwrap();
    assert_eq!(errors.len(), 1, "{out}");
    assert_eq!(errors[0]["code"], "TIMESTAMP_REJECTED");
    assert_eq!(errors[0]["path"], "date");
    assert!(!errors[0]["message"].as_str().unwrap().is_empty(), "{out}");
}
