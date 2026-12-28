// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! The calendar definition format of `spec/definition-v1.md` as Rust types,
//! from which [`schema`] generates `spec/definition-v1.schema.json`.
//!
//! The core parses definitions by hand from `serde_json::Value`, so these
//! types mirror its parser rather than being the core's own types. The tests
//! keep them honest: every conformance vector's definition must validate, and
//! every error vector with a structural error must not
//! (`scripts/check_definition_schema.py`). Rules between fields, which JSON
//! Schema cannot express, are listed in `spec/definition-v1.md`.
//!
//! Field attributes follow the core's parser: `Option<T>` is a field that may
//! be absent or `null`; `#[schemars(with = "T")]` on an `Option<T>` is a field
//! that may be absent but not `null`.
#![forbid(unsafe_code)]
#![allow(dead_code)]

use std::collections::BTreeMap;

use schemars::transform::{RecursiveTransform, transform_subschemas};
use schemars::{JsonSchema, Schema};

/// A fiscalclock calendar definition, spec version 1
/// (https://github.com/Karthik-beta/fiscalclock/blob/main/spec/definition-v1.md).
/// A definition that passes this schema can still fail `validate`: the rules
/// between fields are checked only by the library.
#[derive(JsonSchema)]
#[schemars(
    title = "fiscalclock calendar definition, spec version 1",
    // Where website/scripts/sync.mjs publishes the file.
    extend("$id" = "https://fiscalclock.karthik.nz/schema/definition-v1.schema.json")
)]
#[serde(deny_unknown_fields)]
pub struct Definition {
    /// Must be 1.
    #[schemars(range(min = 1, max = 1))]
    spec_version: i64,
    /// Ignored by the library and left out of the canonical form.
    #[serde(rename = "$schema", default)]
    #[schemars(with = "String")]
    schema: Option<String>,
    year: Year,
    week: Week,
    subdivision: Subdivision,
    naming: Naming,
    /// Changes of the year rule on given dates. Absent or null: the
    /// top-level rule applies to every fiscal year.
    exceptions: Option<Exceptions>,
}

/// How the year is bounded.
#[derive(JsonSchema)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
pub enum Year {
    /// Every fiscal year starts on the same month and day.
    FixedDate {
        start: MonthDay,
        /// Required when `start.day` is 29 or more, invalid otherwise.
        short_month: Option<ShortMonth>,
    },
    /// Every fiscal year is whole weeks, bounded by an anchor rule.
    WeekBased { anchor: YearAnchor },
    /// The fiscal years are listed.
    Table {
        /// The first day of each fiscal year, then the day after the last one.
        #[schemars(length(min = 2))]
        boundaries: Vec<Date>,
    },
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct MonthDay {
    #[schemars(range(min = 1, max = 12))]
    month: u8,
    #[schemars(range(min = 1, max = 31))]
    day: u8,
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum ShortMonth {
    Clamp,
    Next,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct YearAnchor {
    /// Whether the rule fixes the year's last day or its first day.
    edge: Edge,
    #[schemars(range(min = 1, max = 12))]
    month: u8,
    day: AnchorDay,
    rule: Rule,
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Edge {
    End,
    Start,
}

/// A day of the month from 1 to 28, or "last".
#[derive(JsonSchema)]
#[serde(untagged)]
pub enum AnchorDay {
    Day(#[schemars(range(min = 1, max = 28))] u8),
    Last(LastDay),
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum LastDay {
    Last,
}

/// Which qualifying weekday the anchor picks: on or before the target date,
/// on or after it, or the closest.
#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Rule {
    Last,
    First,
    Nearest,
}

/// How weeks run, for the whole calendar.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Week {
    starts_on: Weekday,
    numbering: Numbering,
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Weekday {
    Monday,
    Tuesday,
    Wednesday,
    Thursday,
    Friday,
    Saturday,
    Sunday,
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Numbering {
    ContainsStart,
}

/// How the year is split into quarters and periods.
#[derive(JsonSchema)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
pub enum Subdivision {
    /// Fiscal months, inside a fixed_date year.
    CalendarMonths {
        #[schemars(range(min = 1, max = 31))]
        month_start_day: u8,
        quarters: Positives,
        special_periods: Option<SpecialPeriods>,
    },
    /// Runs of whole weeks.
    WeekPattern {
        /// Weeks in each period: 4, 12 or 13 entries.
        #[schemars(extend("anyOf" = [
            {"minItems": 4, "maxItems": 4},
            {"minItems": 12, "maxItems": 13}
        ]))]
        periods: Positives,
        quarters: Positives,
        /// Required in a week_based year.
        #[serde(default)]
        #[schemars(with = "ExtraWeek")]
        extra_week: Option<ExtraWeek>,
        /// Required in a fixed_date year.
        #[serde(default)]
        #[schemars(with = "Stub")]
        stub: Option<Stub>,
        special_periods: Option<SpecialPeriods>,
    },
    /// Periods that end where an anchor rule puts them, inside a week_based year.
    Anchored {
        /// The calendar month of each period's target date: 4 or 12 entries.
        #[schemars(
            inner(range(min = 1, max = 12)),
            extend("anyOf" = [
                {"minItems": 4, "maxItems": 4},
                {"minItems": 12, "maxItems": 12}
            ])
        )]
        months: Vec<u8>,
        anchor: DayAnchor,
        quarters: Positives,
        special_periods: Option<SpecialPeriods>,
    },
    /// The periods are listed.
    Table {
        /// The first day of each period, then the day after the last one.
        #[schemars(length(min = 2))]
        boundaries: Vec<Date>,
        quarters: Positives,
        #[serde(default)]
        special_periods: NoSpecialPeriods,
    },
}

/// Positive integers, such as the number of periods in each quarter.
#[derive(JsonSchema)]
pub struct Positives(#[schemars(inner(range(min = 1, max = 4_294_967_295u32)))] Vec<u32>);

/// Only `null`, which means absent: special periods are not allowed here.
#[derive(Default, JsonSchema)]
pub struct NoSpecialPeriods(Option<()>);

/// The number of special periods after the last regular period.
#[derive(JsonSchema)]
pub struct SpecialPeriods(#[schemars(range(min = 1, max = 4))] u8);

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct ExtraWeek {
    /// The period that gains the 53rd week as its last week.
    #[schemars(range(min = 1))]
    period: u32,
}

/// The week grid of a stub year.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Stub {
    anchor: StubAnchor,
    absorb: Absorb,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct StubAnchor {
    #[schemars(range(min = 1, max = 12))]
    month: u8,
    day: AnchorDay,
    rule: Rule,
}

#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Absorb {
    FirstAndLast,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct DayAnchor {
    day: AnchorDay,
    rule: Rule,
}

/// How years and periods are numbered and labelled.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Naming {
    /// The name of a scheme in `schemes`.
    default: String,
    #[schemars(extend(
        "minProperties" = 1,
        "maxProperties" = 32,
        "propertyNames" = {"pattern": "^[a-z][a-z0-9_]{0,31}(?![\\s\\S])"}
    ))]
    schemes: BTreeMap<String, Scheme>,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Scheme {
    year_number: YearNumber,
    /// Added to the year number.
    #[serde(default)]
    #[schemars(
        with = "i64",
        range(min = -1_000_000_000, max = 1_000_000_000),
        extend("default" = 0)
    )]
    offset: Option<i64>,
    /// Resolves two-digit years; needed when a template has {yy} without {yyyy}.
    #[schemars(range(min = 100, max = 9999))]
    century_pivot: Option<i64>,
    templates: Templates,
    eras: Option<Eras>,
}

/// Number a fiscal year by the calendar year of its first day, of its last
/// day, or that holds more than half of its days.
#[derive(JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum YearNumber {
    Start,
    End,
    Majority,
}

/// Label templates by level; at least one.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
#[schemars(extend("minProperties" = 1))]
pub struct Templates {
    #[serde(default)]
    #[schemars(with = "String", length(max = 256))]
    year: Option<String>,
    #[serde(default)]
    #[schemars(with = "String", length(max = 256))]
    quarter: Option<String>,
    #[serde(default)]
    #[schemars(with = "String", length(max = 256))]
    period: Option<String>,
    #[serde(default)]
    #[schemars(with = "String", length(max = 256))]
    week: Option<String>,
}

/// An era table for the {era} and {era_year} placeholders.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Eras {
    /// What {era_year} writes for year 1 of an era.
    #[schemars(length(min = 1, max = 256))]
    year_one: String,
    #[schemars(length(min = 1))]
    list: Vec<Era>,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Era {
    #[schemars(length(min = 1, max = 256))]
    name: String,
    /// A year number, offset included, within ±1,000,010,000.
    #[schemars(range(min = -1_000_010_000, max = 1_000_010_000))]
    year_one: i64,
    #[schemars(range(min = -1_000_010_000, max = 1_000_010_000))]
    first_year: i64,
}

#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Exceptions {
    /// The changes of rule, in date order.
    #[schemars(length(min = 1))]
    history: Vec<Change>,
}

/// A year rule in force from `from`, optionally after a transition year.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Change {
    from: Date,
    year: Year,
    subdivision: Subdivision,
    transition: Option<Transition>,
}

/// One fiscal year from `start` to the day before its entry's `from`.
#[derive(JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Transition {
    start: Date,
    subdivision: TransitionSubdivision,
}

#[derive(JsonSchema)]
#[serde(tag = "type", rename_all = "snake_case", deny_unknown_fields)]
pub enum TransitionSubdivision {
    CalendarMonths {
        #[schemars(range(min = 1, max = 28))]
        month_start_day: u8,
        quarters: Positives,
        #[serde(default)]
        special_periods: NoSpecialPeriods,
    },
    WeekPattern {
        #[schemars(extend("minItems" = 1))]
        periods: Positives,
        quarters: Positives,
        #[serde(default)]
        special_periods: NoSpecialPeriods,
    },
}

/// A date written YYYY-MM-DD.
#[derive(JsonSchema)]
#[schemars(extend("format" = "date", "minLength" = 10, "maxLength" = 10))]
pub struct Date(
    #[schemars(regex(pattern = r"^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"))] String,
);

/// The schema as the text of `spec/definition-v1.schema.json`.
pub fn schema() -> String {
    let schema = schemars::generate::SchemaSettings::draft2020_12()
        .with_transform(RecursiveTransform(tidy))
        .into_generator()
        .into_root_schema_for::<Definition>();
    let mut text = serde_json::to_string_pretty(&schema).expect("a schema serialises");
    text.push('\n');
    text
}

/// Drops what schemars adds for Rust's sake: `"default": null` on fields that
/// may be absent but not null, and integer formats such as `"uint8"`, which
/// JSON Schema does not define.
fn tidy(schema: &mut Schema) {
    if let Some(object) = schema.as_object_mut() {
        if object.get("default").is_some_and(|d| d.is_null()) {
            object.remove("default");
        }
        if object
            .get("format")
            .and_then(|f| f.as_str())
            .is_some_and(|f| f.contains("int"))
        {
            object.remove("format");
        }
    }
    transform_subschemas(&mut tidy, schema);
}
