// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Special periods (ADR-0034) in every subdivision type that allows them:
//! the regular periods still tile each fiscal year, the special periods are
//! empty and sit at its end, `locate` never returns them, shifting skips
//! them, and `parse(format(p))` returns `p`, over the whole supported range.

use fiscalclock::{Date, ErrorCode, FiscalCalendar, Level, Period};
use serde_json::{Value, json};

fn naming() -> Value {
    json!({"default": "fy", "schemes": {"fy": {"year_number": "majority", "templates": {
        "year": "FY{yyyy}", "quarter": "FY{yyyy} Q{q}", "period": "FY{yyyy} P{pp}", "week": "FY{yyyy} W{ww}"
    }}}})
}

fn definitions() -> Vec<Value> {
    let week = json!({"starts_on": "sunday", "numbering": "contains_start"});
    let nrf = json!({"type": "week_based", "anchor": {"month": 1, "day": "last", "rule": "nearest", "edge": "end"}});
    let fixed = json!({"type": "fixed_date", "start": {"month": 4, "day": 1}});
    let mut out = Vec::new();
    for s in 1..=4 {
        out.push(json!({"spec_version": 1, "year": fixed, "week": week, "naming": naming(),
            "subdivision": {"type": "calendar_months", "month_start_day": 1, "quarters": [3, 3, 3, 3], "special_periods": s}}));
        out.push(json!({"spec_version": 1, "year": nrf, "week": week, "naming": naming(),
            "subdivision": {"type": "week_pattern", "periods": [4, 5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4], "quarters": [3, 3, 3, 3],
                "extra_week": {"period": 12}, "special_periods": s}}));
    }
    out.push(json!({"spec_version": 1, "year": {"type": "fixed_date", "start": {"month": 1, "day": 1}}, "week": week, "naming": naming(),
        "subdivision": {"type": "week_pattern", "periods": [13, 13, 13, 13], "quarters": [1, 1, 1, 1], "special_periods": 2,
            "stub": {"anchor": {"month": 4, "day": 1, "rule": "nearest"}, "absorb": "first_and_last"}}}));
    out.push(json!({"spec_version": 1, "year": {"type": "week_based", "anchor": {"month": 12, "day": "last", "rule": "last", "edge": "end"}},
        "week": {"starts_on": "monday", "numbering": "contains_start"}, "naming": naming(),
        "subdivision": {"type": "anchored", "months": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "anchor": {"day": "last", "rule": "last"},
            "quarters": [3, 3, 3, 3], "special_periods": 1}}));
    out
}

fn check_year(cal: &FiscalCalendar, year: &Period, special: u32, definition: &Value) {
    let periods = cal.children(year, Level::Period).unwrap();
    let n = periods.len() as u32 - special;
    let (regular, extra) = periods.split_at(n as usize);
    assert_eq!(regular[0].start, year.start, "{definition}");
    assert_eq!(
        regular.last().unwrap().end_exclusive,
        year.end_exclusive,
        "{definition}"
    );
    for w in regular.windows(2) {
        assert_eq!(w[0].end_exclusive, w[1].start, "{definition}");
    }
    assert!(regular.iter().all(|p| p.days > 0), "{definition}");
    let last_quarter = cal.children(year, Level::Quarter).unwrap().pop().unwrap();
    let in_last_quarter = cal.children(&last_quarter, Level::Period).unwrap();
    for (j, p) in extra.iter().enumerate() {
        assert_eq!(p.index, Some(n + 1 + j as u32));
        assert_eq!(
            (p.start, p.end_exclusive, p.days),
            (year.end_exclusive, year.end_exclusive, 0),
            "{definition}"
        );
        assert!(!p.has_extra_week);
        assert_eq!(cal.parent(p).unwrap(), last_quarter, "{definition}");
        assert!(in_last_quarter.contains(p), "{definition}");
        assert_eq!(
            cal.children(p, Level::Week).map(|w| w.len()).unwrap_or(0),
            0
        );
        assert_eq!(
            cal.shift(p, 1).unwrap_err().code,
            ErrorCode::InvalidArgument
        );
        assert_eq!(cal.period(Level::Period, p.year, p.index).unwrap(), *p);
    }
    for p in &periods {
        let label = cal.format(p, None).unwrap();
        assert_eq!(&cal.parse(&label).unwrap(), p, "{label} under {definition}");
    }
    // Shifting the last regular period by one reaches period 1 of the next year.
    if let Ok(next) = cal.shift(&regular[n as usize - 1], 1) {
        assert_eq!(
            (next.index, next.start),
            (Some(1), year.end_exclusive),
            "{definition}"
        );
    }
    // locate never returns a special period.
    let mut d = year.start;
    while d < year.end_exclusive {
        assert!(
            cal.locate(d).unwrap().period.index.unwrap() <= n,
            "{definition}"
        );
        d = d.checked_add_days(13).unwrap();
    }
    assert!(
        cal.period(Level::Period, year.year, Some(n + special + 1))
            .is_err()
    );
}

#[test]
fn special_periods_are_empty_and_at_the_year_end() {
    for definition in definitions() {
        let special = definition["subdivision"]["special_periods"]
            .as_u64()
            .unwrap() as u32;
        let cal = FiscalCalendar::from_json(&definition.to_string()).unwrap();
        for at in [
            "0003-06-01",
            "2023-06-01",
            "2024-06-01",
            "2026-06-01",
            "9998-06-01",
        ] {
            let year = cal.locate(Date::parse_iso(at).unwrap()).unwrap().year;
            check_year(&cal, &year, special, &definition);
        }
    }
}
