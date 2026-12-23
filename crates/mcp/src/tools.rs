// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The tool table. To add a tool, add one entry to [`TOOLS`] and its `run`
//! function, and calls of it to `tests/session.jsonl`.

use std::collections::BTreeMap;

use fiscalclock::{FiscalCalendar, json};
use serde::Deserialize;
use serde::de::IgnoredAny;
use serde_json::value::RawValue;

use crate::quote;

const MAX_DATES: usize = 100;
/// A result travels twice, as structured content and as text.
const MAX_RESULT_BYTES: usize = 1 << 20;

/// JSON text: a result, or `{"errors":[…]}`.
type Outcome = Result<String, String>;

struct Tool {
    name: &'static str,
    title: &'static str,
    description: &'static str,
    /// The members of the input schema's `properties`.
    input: &'static str,
    /// The input schema's `required`, as JSON.
    required: &'static str,
    /// The output schema, whose root must be an object: revisions before
    /// 2026-07-28 allow no other structured content.
    output: &'static str,
    run: fn(&str) -> Outcome,
}

macro_rules! definition {
    () => {
        r#""definition":{"type":"object","description":"The fiscal calendar, as a fiscalclock definition. validate_calendar's description has an example, and https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md the full format."}"#
    };
}

macro_rules! level {
    () => {
        r#""level":{"type":"string","enum":["year","quarter","period","week"],"description":"A period is the subdivision below the quarter, usually a month or 4 to 5 weeks."}"#
    };
}

macro_rules! period {
    () => {
        r#"{"type":"object","properties":{"level":{"type":"string","enum":["year","quarter","period","week"]},"year":{"type":"integer","description":"Fiscal year number"},"index":{"type":["integer","null"],"description":"Position in the fiscal year, from 1; null for a year"},"start":{"type":"string","format":"date"},"end_exclusive":{"type":"string","format":"date","description":"The day after the last day"},"last_day":{"type":"string","format":"date"},"days":{"type":"integer"},"weeks":{"type":["integer","null"],"description":"null when the calendar's periods are not whole weeks"},"has_extra_week":{"type":"boolean","description":"Whether it contains, or is, the extra week of a long year"}},"required":["level","year","index","start","end_exclusive","last_day","days","weeks","has_extra_week"]}"#
    };
}

const TOOLS: &[Tool] = &[
    Tool {
        name: "validate_calendar",
        title: "Validate a fiscal calendar",
        description: r#"Checks a fiscal calendar definition, and returns its calendar_id (a hash of its content) and canonical form, or every error with its path and usually a hint. Example, a year from 1 April to 31 March named by the year it starts in: {"spec_version":1,"year":{"type":"fixed_date","start":{"month":4,"day":1}},"week":{"starts_on":"monday","numbering":"contains_start"},"subdivision":{"type":"calendar_months","month_start_day":1,"quarters":[3,3,3,3]},"naming":{"default":"fy","schemes":{"fy":{"year_number":"start","templates":{"year":"FY{yyyy}","quarter":"Q{q} FY{yyyy}"}}}}}. Years of 52 or 53 weeks use year.type "week_based" and subdivision.type "week_pattern"."#,
        input: definition!(),
        required: r#"["definition"]"#,
        output: r#"{"type":"object","properties":{"ok":{"type":"boolean","const":true},"calendar_id":{"type":"string"},"canonical":{"type":"string","description":"The canonical form of the definition, as JSON text"}},"required":["ok","calendar_id","canonical"]}"#,
        run: validate_calendar,
    },
    Tool {
        name: "describe_calendar",
        title: "Describe a fiscal calendar",
        description: "States a whole calendar definition in one paragraph of plain English, for the user to confirm. With from and to, it also returns the dates of those fiscal years, to compare with published ones. Its wording may change between versions, so do not parse it.",
        input: concat!(
            definition!(),
            r#","from":{"type":"integer","description":"First fiscal year number to list. Give from and to together, or neither."},"to":{"type":"integer","description":"Last fiscal year number to list, included"}"#
        ),
        required: r#"["definition"]"#,
        output: concat!(
            r#"{"type":"object","properties":{"calendar_id":{"type":"string"},"description":{"type":"string"},"years":{"type":"array","description":"Empty when no from and to were given","items":"#,
            period!(),
            r#"}},"required":["calendar_id","description","years"]}"#
        ),
        run: describe_calendar,
    },
    Tool {
        name: "infer_calendar",
        title: "Infer a fiscal calendar from dates",
        description: "Finds the calendar definitions that fit known last days of fiscal years, and of quarters if known. It tries only common shapes, so no candidates does not mean that no calendar fits. Every candidate gives all the dates, and their order is not evidence. undetermined lists the paths whose values are placeholders: ask the user about each one. diverges gives a date that tells a candidate from the first one: ask whether the first one's level ends that day, then call again with the answer.",
        input: r#""year_ends":{"type":"array","items":{"type":"string","format":"date"},"minItems":1,"maxItems":400,"description":"Last days of fiscal years, YYYY-MM-DD, in any order"},"quarter_ends":{"type":"array","items":{"type":"string","format":"date"},"maxItems":400,"description":"Last days of quarters, YYYY-MM-DD, in any order"}"#,
        required: r#"["year_ends"]"#,
        output: r#"{"type":"object","properties":{"candidates":{"type":"array","items":{"type":"object","properties":{"definition":{"type":"object","description":"A complete, valid definition"},"undetermined":{"type":"array","items":{"type":"string"},"description":"Paths in definition whose values are placeholders that the dates cannot decide"},"diverges":{"type":["object","null"],"description":"The earliest day that ends a level in only one of this candidate and the first; null for the first candidate","properties":{"date":{"type":"string","format":"date"},"level":{"type":"string","enum":["year","quarter","period"]},"this_candidate":{"type":"boolean","description":"Whether it is this candidate whose level ends that day"}},"required":["date","level","this_candidate"]}},"required":["definition","undetermined","diverges"]}}},"required":["candidates"]}"#,
        run: infer_calendar,
    },
    Tool {
        name: "locate_dates",
        title: "Locate dates in a fiscal calendar",
        description: "Finds the fiscal year, quarter, period and week that each date falls in, with their bounds and the day's position in each. Takes 1 to 100 dates and returns the locations in the same order.",
        input: concat!(
            definition!(),
            r#","dates":{"type":"array","items":{"type":"string","format":"date"},"minItems":1,"maxItems":100,"description":"Dates as YYYY-MM-DD, without a time or zone"}"#
        ),
        required: r#"["definition","dates"]"#,
        output: concat!(
            r##"{"type":"object","properties":{"locations":{"type":"array","items":{"type":"object","properties":{"date":{"type":"string","format":"date"},"year":{"$ref":"#/$defs/period"},"quarter":{"$ref":"#/$defs/period"},"period":{"$ref":"#/$defs/period"},"week":{"$ref":"#/$defs/period"},"day_of_year":{"type":"integer"},"day_of_quarter":{"type":"integer"},"day_of_period":{"type":"integer"},"day_of_week":{"type":"integer","description":"From 1, counted from the calendar's first day of the week"}},"required":["date","year","quarter","period","week","day_of_year","day_of_quarter","day_of_period","day_of_week"]}}},"required":["locations"],"$defs":{"period":"##,
            period!(),
            "}}"
        ),
        run: locate_dates,
    },
    Tool {
        name: "get_period",
        title: "Get a fiscal period",
        description: "Returns one fiscal year, quarter, period or week: its bounds, its length, and its label in every naming scheme that has one for it. Name it by label, written as the calendar's own templates write it, or by level, year and index, but not both.",
        input: concat!(
            definition!(),
            r#","label":{"type":"string","description":"A label exactly as the calendar's templates write it"},"#,
            level!(),
            r#","year":{"type":"integer","description":"Fiscal year number under the default naming scheme"},"index":{"type":"integer","description":"Position in the fiscal year, from 1. Leave it out for a year."}"#
        ),
        required: r#"["definition"]"#,
        output: concat!(
            r#"{"type":"object","properties":{"period":"#,
            period!(),
            r#","labels":{"type":"array","items":{"type":"object","properties":{"label":{"type":"string"},"scheme":{"type":"string","description":"The naming scheme's name in the definition"}},"required":["label","scheme"]}}},"required":["period","labels"]}"#
        ),
        run: get_period,
    },
    Tool {
        name: "list_periods",
        title: "List fiscal periods in a date range",
        description: "Lists every fiscal year, quarter, period or week that shares at least one day with a date range, in order. The first and last may reach outside the range. The range is at most 146,097 days (400 years), and the result at most 1 MiB of JSON, about 5,000 periods.",
        input: concat!(
            definition!(),
            ",",
            level!(),
            r#","start":{"type":"string","format":"date","description":"First day of the range, YYYY-MM-DD"},"end_exclusive":{"type":"string","format":"date","description":"The day after the last day of the range, YYYY-MM-DD"}"#
        ),
        required: r#"["definition","level","start","end_exclusive"]"#,
        output: concat!(
            r#"{"type":"object","properties":{"periods":{"type":"array","items":"#,
            period!(),
            r#"}},"required":["periods"]}"#
        ),
        run: list_periods,
    },
];

/// The `tools` array of a `tools/list` result.
pub(crate) fn list() -> String {
    let tools: Vec<String> = TOOLS
        .iter()
        .map(|t| {
            format!(
                r#"{{"name":"{}","title":"{}","description":{},"inputSchema":{{"type":"object","properties":{{{}}},"required":{},"additionalProperties":false}},"outputSchema":{},"annotations":{{"readOnlyHint":true,"destructiveHint":false,"idempotentHint":true,"openWorldHint":false}}}}"#,
                t.name,
                t.title,
                quote(t.description),
                t.input,
                t.required,
                t.output
            )
        })
        .collect();
    format!("[{}]", tools.join(","))
}

/// Runs a tool on its `arguments` object, or returns `None` for an unknown name.
pub(crate) fn call(name: &str, arguments: &str) -> Option<Outcome> {
    let tool = TOOLS.iter().find(|t| t.name == name)?;
    Some((tool.run)(arguments).and_then(|out| {
        if out.len() > MAX_RESULT_BYTES {
            return Err(invalid(
                "",
                "the result is over 1 MiB; ask for less at once",
            ));
        }
        Ok(out)
    }))
}

type Raw<'a> = Option<&'a RawValue>;

fn validate_calendar(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        definition: Raw<'a>,
    }
    let a: Args = parse(arguments)?;
    run(&calendar(a.definition)?, "validate", &[])
}

fn describe_calendar(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        definition: Raw<'a>,
        #[serde(borrow)]
        from: Raw<'a>,
        #[serde(borrow)]
        to: Raw<'a>,
    }
    let a: Args = parse(arguments)?;
    let cal = calendar(a.definition)?;
    let years = if a.from.is_some() || a.to.is_some() {
        run(&cal, "years", &[("from", a.from), ("to", a.to)])?
    } else {
        "[]".to_owned()
    };
    let described = run(&cal, "describe", &[])?;
    let members = described.trim_end_matches('}');
    Ok(format!(r#"{members},"years":{years}}}"#))
}

fn infer_calendar(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        year_ends: Raw<'a>,
        #[serde(borrow)]
        quarter_ends: Raw<'a>,
    }
    let a: Args = parse(arguments)?;
    let args = [("year_ends", a.year_ends), ("quarter_ends", a.quarter_ends)];
    outcome(json::infer(&object(&args)))
}

fn locate_dates(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        definition: Raw<'a>,
        #[serde(borrow)]
        dates: Raw<'a>,
    }
    let a: Args = parse(arguments)?;
    let dates: Vec<&RawValue> = a
        .dates
        .and_then(|d| serde_json::from_str(d.get()).ok())
        .filter(|d: &Vec<_>| (1..=MAX_DATES).contains(&d.len()))
        .ok_or_else(|| invalid("dates", "dates must be an array of 1 to 100 dates"))?;
    let cal = calendar(a.definition)?;
    let mut locations = Vec::with_capacity(dates.len());
    for (i, date) in dates.into_iter().enumerate() {
        let location = run(&cal, "locate", &[("date", Some(date))])
            // The error's own path is the first in the text: only its code comes before it.
            .map_err(|e| e.replacen(r#""path":"date""#, &format!(r#""path":"dates[{i}]""#), 1))?;
        locations.push(location);
    }
    Ok(format!(r#"{{"locations":[{}]}}"#, locations.join(",")))
}

fn get_period(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        definition: Raw<'a>,
        #[serde(borrow)]
        label: Raw<'a>,
        #[serde(borrow)]
        level: Raw<'a>,
        #[serde(borrow)]
        year: Raw<'a>,
        #[serde(borrow)]
        index: Raw<'a>,
    }
    /// The part of a definition that names its schemes.
    #[derive(Deserialize)]
    struct Definition {
        naming: Naming,
    }
    #[derive(Deserialize)]
    struct Naming {
        schemes: BTreeMap<String, IgnoredAny>,
    }

    let a: Args = parse(arguments)?;
    let coordinates = [("level", a.level), ("year", a.year), ("index", a.index)];
    let given = coordinates.iter().any(|(_, value)| value.is_some());
    if a.label.is_some() == given {
        return Err(invalid(
            "label",
            "give either label, or level and year with the index of a quarter, period or week",
        ));
    }
    let cal = calendar(a.definition)?;
    let period = if given {
        run(&cal, "period", &coordinates)?
    } else {
        run(&cal, "parse", &[("label", a.label)])?
    };
    let Definition { naming } = serde_json::from_str(cal.canonical_json())
        .map_err(|e| invalid("definition", &e.to_string()))?;
    // `format` fails here only when a scheme has no template or era for the
    // period, and then the scheme has no label to list.
    let labels: Vec<String> = naming
        .schemes
        .keys()
        .map(|s| format!(r#"{{"period":{period},"scheme":{}}}"#, quote(s)))
        .map(|args| cal.call_json("format", &args))
        .filter(|out| !is_errors(out))
        .collect();
    Ok(format!(
        r#"{{"period":{period},"labels":[{}]}}"#,
        labels.join(",")
    ))
}

fn list_periods(arguments: &str) -> Outcome {
    #[derive(Deserialize)]
    #[serde(deny_unknown_fields)]
    struct Args<'a> {
        #[serde(borrow)]
        definition: Raw<'a>,
        #[serde(borrow)]
        level: Raw<'a>,
        #[serde(borrow)]
        start: Raw<'a>,
        #[serde(borrow)]
        end_exclusive: Raw<'a>,
    }
    let a: Args = parse(arguments)?;
    let args = [
        ("level", a.level),
        ("start", a.start),
        ("end_exclusive", a.end_exclusive),
    ];
    let periods = run(&calendar(a.definition)?, "overlapping", &args)?;
    Ok(format!(r#"{{"periods":{periods}}}"#))
}

fn parse<'a, T: Deserialize<'a>>(arguments: &'a str) -> Result<T, String> {
    serde_json::from_str(arguments).map_err(|e| invalid("", &e.to_string()))
}

fn calendar(definition: Raw) -> Result<FiscalCalendar, String> {
    let text = definition.ok_or_else(|| invalid("definition", "definition is required"))?;
    FiscalCalendar::from_json(text.get()).map_err(|e| json::errors_json(e.as_slice()))
}

fn run(cal: &FiscalCalendar, op: &str, args: &[(&str, Raw)]) -> Outcome {
    outcome(cal.call_json(op, &object(args)))
}

/// A JSON object of the arguments that were given. The core says which of the
/// others it needs.
fn object(args: &[(&str, Raw)]) -> String {
    let given: Vec<String> = args
        .iter()
        .filter_map(|(name, value)| Some(format!(r#""{name}":{}"#, (*value)?.get())))
        .collect();
    format!("{{{}}}", given.join(","))
}

fn outcome(out: String) -> Outcome {
    if is_errors(&out) { Err(out) } else { Ok(out) }
}

fn is_errors(out: &str) -> bool {
    out.starts_with(r#"{"errors":"#)
}

/// An error of the server's own, in the core's form.
fn invalid(path: &str, message: &str) -> String {
    format!(
        r#"{{"errors":[{{"code":"INVALID_ARGUMENT","path":"{path}","message":{},"hint":null,"details":null}}]}}"#,
        quote(message)
    )
}
