// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! `infer` against the cited calendars (Gate F item 2, as ADR-0046 amends it)
//! and against random definitions of the shapes it covers (ADR-0047).

mod common;

use std::collections::BTreeSet;
use std::path::Path;

use common::{WEEKDAYS, cal, d, fixed_date, proptest_config, week_based};
use fiscalclock::{Date, FiscalCalendar, Level, Period, json};
use proptest::prelude::*;
use serde_json::{Value, json as value};

fn candidates(year_ends: &[String], quarter_ends: &[String]) -> Vec<Value> {
    let args = value!({"year_ends": year_ends, "quarter_ends": quarter_ends}).to_string();
    let out: Value = serde_json::from_str(&json::infer(&args)).unwrap();
    out["candidates"]
        .as_array()
        .unwrap_or_else(|| panic!("{args} -> {out}"))
        .clone()
}

/// Whether `candidate` is `truth` in every field it does not list as undetermined.
fn matches(candidate: &Value, truth: &Value) -> bool {
    let open = |path: &str| {
        candidate["undetermined"]
            .as_array()
            .unwrap()
            .iter()
            .any(|p| p == path)
    };
    let blocks = |v: &Value| {
        let mut v: Value = serde_json::from_str(cal(v).canonical_json()).unwrap();
        for path in ["naming", "subdivision", "week.starts_on"] {
            if open(path) {
                *v.pointer_mut(&format!("/{}", path.replace('.', "/")))
                    .unwrap() = Value::Null;
            }
        }
        if open("subdivision.extra_week.period") {
            // The dates fix the quarter that holds the extra week, not its period.
            let s = &v["subdivision"];
            let mut left = s["extra_week"]["period"].as_u64().unwrap();
            let quarter = s["quarters"].as_array().unwrap().iter().position(|q| {
                let q = q.as_u64().unwrap();
                let here = left <= q;
                left = left.saturating_sub(q);
                here
            });
            v["subdivision"]["extra_week"] = value!(quarter);
        }
        v
    };
    blocks(&candidate["definition"]) == blocks(truth)
}

fn period(c: &FiscalCalendar, level: &str, date: Date) -> Period {
    let l = c.locate(date).unwrap();
    match level {
        "year" => l.year,
        "quarter" => l.quarter,
        _ => l.period,
    }
}

/// Every candidate is a valid definition that gives every date, and from the
/// first candidate it differs exactly as `diverges` says.
fn check_candidates(found: &[Value], year_ends: &[String], quarter_ends: &[String]) {
    let cals: Vec<_> = found.iter().map(|c| cal(&c["definition"])).collect();
    for (i, (c, candidate)) in cals.iter().zip(found).enumerate() {
        for (level, dates) in [("year", year_ends), ("quarter", quarter_ends)] {
            for date in dates {
                assert_eq!(period(c, level, d(date)).last_day(), d(date), "{candidate}");
            }
        }
        let diverges = &candidate["diverges"];
        assert_eq!(diverges.is_null(), i == 0, "{candidate}");
        if i > 0 {
            let date = d(diverges["date"].as_str().unwrap());
            let level = diverges["level"].as_str().unwrap();
            let ends_here = period(c, level, date).last_day() == date;
            let ends_in_first = period(&cals[0], level, date).last_day() == date;
            assert_ne!(ends_here, ends_in_first, "{candidate}");
            assert_eq!(diverges["this_candidate"], ends_here, "{candidate}");
        }
    }
}

/// Cited vectors that Gate F item 2 does not apply to, with the reason.
const EXCLUDED: [(&str, &str); 7] = [
    (
        "care-com-10q-rule-conflict",
        "an anchored subdivision, and the definition is invalid",
    ),
    (
        "linde-india-annual-report-2022-23-transition",
        "exceptions.history",
    ),
    (
        "nrf-53-week-years",
        "the source gives the number of weeks of each year, not its end date",
    ),
    (
        "pghh-annual-report-2024-25-transition",
        "exceptions.history",
    ),
    (
        "pghh-annual-report-2025-26-transition",
        "exceptions.history",
    ),
    (
        "siemens-india-annual-report-2024-26-transition",
        "exceptions.history",
    ),
    ("vishay-10q-quarter-ends", "a stub year"),
];

#[test]
fn cited_definitions_are_found_from_their_reported_dates() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../conformance/vectors/cited");
    let (mut covered, mut excluded) = (0, BTreeSet::new());
    for entry in std::fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        let vector: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        let name = vector["name"].as_str().unwrap();
        if EXCLUDED.iter().any(|(n, _)| *n == name) {
            excluded.insert(name.to_owned());
            continue;
        }
        let reported = |level: &str| -> Vec<String> {
            vector["cases"]
                .as_array()
                .unwrap()
                .iter()
                .filter(|c| c["op"] == "period" && c["args"]["level"] == level)
                .filter_map(|c| {
                    let result = c.get("expect").or(c.get("expect_subset"))?;
                    Some(result["last_day"].as_str()?.to_owned())
                })
                .collect()
        };
        let (years, quarters) = (reported("year"), reported("quarter"));
        let found = candidates(&years, &quarters);
        // Every candidate gives every reported date, so the dates cannot tell
        // the correct one from the others: they are tied.
        check_candidates(&found, &years, &quarters);
        assert!(
            found.iter().any(|c| matches(c, &vector["definition"])),
            "{name}: {years:?} {quarters:?} -> {found:?}"
        );
        // The order puts the correct year rule first for every one of them.
        assert_eq!(
            found[0]["definition"]["year"]["type"], vector["definition"]["year"]["type"],
            "{name}"
        );
        assert_eq!(
            found[0]["definition"]["year"]["anchor"], vector["definition"]["year"]["anchor"],
            "{name}"
        );
        covered += 1;
    }
    assert_eq!(excluded.len(), EXCLUDED.len(), "a stale exclusion");
    assert!(covered >= 10, "only {covered} cited vectors covered");
}

fn covered_definition() -> impl Strategy<Value = Value> {
    let fixed = (1..=12u32, 1..=28u32, 0..7usize)
        .prop_map(|(m, day, w)| fixed_date(m, day, None, WEEKDAYS[w], &[3, 3, 3, 3], "end"));
    let patterns: Vec<(Vec<u32>, Vec<u32>)> = vec![
        ([4, 4, 5].repeat(4), vec![3, 3, 3, 3]),
        ([4, 5, 4].repeat(4), vec![3, 3, 3, 3]),
        ([5, 4, 4].repeat(4), vec![3, 3, 3, 3]),
        (vec![4; 13], vec![3, 3, 3, 4]),
        (vec![4; 13], vec![4, 3, 3, 3]),
        (vec![4; 13], vec![3, 4, 3, 3]),
        (vec![4; 13], vec![3, 3, 4, 3]),
    ];
    let week = (
        0..7usize,
        1..=12u32,
        prop::sample::select(vec!["last", "nearest"]),
        prop::sample::select(patterns),
        any::<prop::sample::Index>(),
    )
        .prop_map(|(w, month, rule, (periods, quarters), extra)| {
            week_based(
                WEEKDAYS[w],
                "end",
                month,
                value!("last"),
                rule,
                &periods,
                &quarters,
                extra.index(periods.len()) as u32 + 1,
                if month == 12 { "majority" } else { "end" },
            )
        });
    prop_oneof![fixed, week]
}

proptest! {
    #![proptest_config(proptest_config(64))]

    /// Twelve consecutive year ends leave one year rule, and the quarter ends
    /// of those years leave the true quarters and extra-week quarter.
    #[test]
    fn a_covered_definition_is_recovered(definition in covered_definition(), first in 1900..2188i32) {
        let c = cal(&definition);
        let years = c.years(first, first + 11).unwrap();
        let ends = |ps: &[Period]| ps.iter().map(|p| p.last_day().to_string()).collect::<Vec<_>>();
        let year_ends = ends(&years);
        let quarter_ends: Vec<String> = years
            .iter()
            .flat_map(|y| ends(&c.children(y, Level::Quarter).unwrap()))
            .collect();

        let found = candidates(&year_ends, &[]);
        check_candidates(&found, &year_ends, &[]);
        prop_assert_eq!(found.len(), 1);
        prop_assert!(matches(&found[0], &definition), "{} from {}", found[0], definition);

        let found = candidates(&year_ends, &quarter_ends);
        check_candidates(&found, &year_ends, &quarter_ends);
        let right = found.iter().filter(|c| matches(c, &definition)).count();
        prop_assert_eq!(right, 1, "{:?} from {}", found, definition);
        // Only the order of 4- and 5-week periods is left open.
        prop_assert!(found.len() == 1 || found.len() == 3, "{}", found.len());
    }
}

#[test]
fn any_dates_give_a_bounded_result() {
    // One month-end date given as both a year and a quarter end fits the most definitions.
    let day = ["2023-09-30".to_owned()];
    let found = candidates(&day, &day);
    assert_eq!(found.len(), 57);
    check_candidates(&found, &day, &day);

    // The edges of the calendar: no supported fiscal year ends on these days.
    for date in ["0001-01-01", "0001-06-30", "9999-12-31"] {
        assert_eq!(candidates(&[date.to_owned()], &[]), Vec::<Value>::new());
    }
    // A year that ends late in the range can have no later divergence.
    assert!(!candidates(&["9999-09-30".to_owned()], &["9999-09-30".to_owned()]).is_empty());
    // The first of a month after a day 29 to 31 start: not a covered year.
    assert!(
        candidates(&["2024-05-29".to_owned()], &[])
            .iter()
            .all(|c| c["definition"]["year"]["type"] == "week_based")
    );

    let most = vec![day[0].clone(); 400];
    assert_eq!(candidates(&most, &most).len(), 57);
    let out =
        json::infer(&value!({"year_ends": day, "quarter_ends": vec![&day[0]; 401]}).to_string());
    assert!(
        out.contains(r#""code":"INVALID_ARGUMENT","path":"quarter_ends""#),
        "{out}"
    );
    for args in ["", "[]", r#"{"year_ends":[],"year_ends":[]}"#] {
        let out = json::infer(args);
        assert!(
            out.contains(r#""code":"INVALID_ARGUMENT","path":"""#),
            "{out}"
        );
    }
}
