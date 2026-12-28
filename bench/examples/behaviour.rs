// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Writes a calendar's answers for every day from 1990 to 2060, for
//! scripts/behaviour.py, which builds this file against two versions of the
//! core and compares what they write.
//!
//! It writes the folder it was built in, so that a reused build of the other
//! version cannot pass for this one. Then it reads one definition per line and
//! writes one block per definition: a line `#`, then `call <operation> <arguments> <answer>`, `days <first> <last> <answer>`
//! for each run of days with one answer, and `period <level> <year> <index> <answer>`.
//! It uses only the JSON API, so changes inside the core do not break it. An
//! answer that it cannot read stops it, so a new format never looks like no change.

#![forbid(unsafe_code)]

use std::io::{self, BufRead, Write};

use fiscalclock::{FiscalCalendar, json};

/// Calls outside the supported range, or outside the calendar.
const PROBES: [(&str, &str); 9] = [
    ("locate", r#"{"date":"0001-01-01"}"#),
    ("locate", r#"{"date":"9999-12-31"}"#),
    ("locate", r#"{"date":"2023-02-29"}"#),
    ("period", r#"{"level":"year","year":0}"#),
    ("period", r#"{"level":"year","year":10000}"#),
    ("period", r#"{"level":"quarter","year":2024,"index":0}"#),
    ("period", r#"{"level":"quarter","year":2024,"index":5}"#),
    ("period", r#"{"level":"period","year":2024,"index":14}"#),
    ("period", r#"{"level":"week","year":2024,"index":54}"#),
];
const LEVELS: [&str; 4] = ["year", "quarter", "period", "week"];

fn main() -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    writeln!(out, "{}", env!("CARGO_MANIFEST_DIR"))?;
    for definition in io::stdin().lock().lines() {
        writeln!(out, "#")?;
        answers(&definition?, &mut out)?;
    }
    out.flush()
}

fn answers(definition: &str, out: &mut impl Write) -> io::Result<()> {
    writeln!(
        out,
        "call validate {{}} {}",
        stable(&json::validate(definition))
    )?;
    let Ok(calendar) = FiscalCalendar::from_json(definition) else {
        return Ok(());
    };
    for (op, args) in PROBES {
        writeln!(
            out,
            "call {op} {args} {}",
            stable(&calendar.call_json(op, args))
        )?;
    }
    let mut run = (String::new(), String::new(), String::new());
    let mut asked = [const { String::new() }; 3];
    for date in days() {
        let located = calendar.call_json("locate", &format!(r#"{{"date":"{date}"}}"#));
        let place = (!is_error(&located)).then(|| {
            LEVELS.map(|level| {
                let key = format!("\"{level}\":{{");
                let at = located.find(&key).expect("locate returns every level");
                let period = &located[at + key.len()..];
                (field(period, "year"), field(period, "index"))
            })
        });
        let answer = match place {
            Some([(year, _), (_, quarter), (_, period), (_, week)]) => {
                format!("{year} {quarter} {period} {week}")
            }
            None => stable(&located),
        };
        if answer == run.2 {
            run.1 = date;
            continue;
        }
        write_run(out, &run)?;
        run = (date.clone(), date, answer);
        // The bounds come from `period`, once for each year, quarter and period.
        for ((level, (year, index)), last) in LEVELS
            .iter()
            .zip(place.into_iter().flatten())
            .zip(&mut asked)
        {
            let coordinates = format!(r#"{{"level":"{level}","year":{year},"index":{index}}}"#);
            if coordinates != *last {
                let bounds = calendar.call_json("period", &coordinates);
                let answer = if is_error(&bounds) {
                    stable(&bounds)
                } else {
                    ["start", "last_day", "days", "weeks", "has_extra_week"]
                        .map(|key| field(&bounds, key))
                        .join(" ")
                };
                writeln!(out, "period {level} {year} {index} {answer}")?;
                *last = coordinates;
            }
        }
    }
    write_run(out, &run)
}

fn write_run(
    out: &mut impl Write,
    (first, last, answer): &(String, String, String),
) -> io::Result<()> {
    if first.is_empty() {
        return Ok(());
    }
    writeln!(out, "days {first} {last} {answer}")
}

/// Every date from 1990-01-01 to 2060-12-31, without the core's own arithmetic.
fn days() -> impl Iterator<Item = String> {
    (1990..=2060).flat_map(|year| {
        (1..=12).flat_map(move |month| {
            let length = match month {
                2 if year % 4 == 0 => 29, // 2000 is a leap year, and no other century is in range
                2 => 28,
                4 | 6 | 9 | 11 => 30,
                _ => 31,
            };
            (1..=length).map(move |day| format!("{year}-{month:02}-{day:02}"))
        })
    })
}

fn is_error(answer: &str) -> bool {
    answer.starts_with(r#"{"errors":"#)
}

/// A key's value in one JSON object of numbers, dates and booleans, without quotes.
fn field<'a>(object: &'a str, key: &str) -> &'a str {
    let name = format!("\"{key}\":");
    let at = object
        .find(&name)
        .unwrap_or_else(|| panic!("no {key} in {object}"));
    let value = &object[at + name.len()..];
    let end = value.find([',', '}']).expect("the object ends");
    value[..end].trim_matches('"')
}

/// An answer without its messages and hints, whose wording is not part of the
/// contract (spec/api-v1.md). Quotes inside JSON strings are escaped, so these
/// keys cannot occur in one.
fn stable(answer: &str) -> String {
    let mut out = String::new();
    let mut rest = answer;
    while let Some((before, wording)) = rest.split_once(r#","message":"#) {
        let (_, details) = wording
            .split_once(r#","details":"#)
            .expect("details follow the message and hint");
        out += before;
        out += r#","details":"#;
        rest = details;
    }
    out + rest
}
