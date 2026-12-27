// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
//! Compares the crate with the Lean model in `formal/` (ADR-0054) on seeded
//! random definitions without `exceptions`, valid and invalid, and on dates.
//! Each query is one line, a definition or a date in the definition before it;
//! both sides append their answer, and the lines must be equal.
//! `formal/Compare.lean` describes the lines.
//!
//! Ignored unless asked for, because it needs the model's executable:
//! `LEAN_COMPARE_BIN=formal/.lake/build/bin/compare cargo test --release -p
//! fiscalclock --test lean_model -- --ignored --nocapture`, after
//! `lake build compare` in `formal/`. `LEAN_COMPARE_LARGE=1` takes every
//! `year` block without a table, more definitions of each kind and more dates.

mod common;
#[allow(dead_code)]
mod reference;

use std::collections::{BTreeMap, BTreeSet};
use std::fs::File;
use std::process::Command;

use common::*;
use fiscalclock::{Date, ErrorCode, Errors, FiscalCalendar, Level, Location};
use reference::cases::{Rng, compose};
use serde_json::{Value, json};

const SEED: u64 = 0x1EA4_0054;
const RULES: [&str; 3] = ["last", "first", "nearest"];

/// `None` is `"last"`.
type AnchorDay = Option<u32>;

#[derive(Clone)]
enum Year {
    Fixed {
        month: u32,
        day: u32,
        short: Option<&'static str>,
    },
    Week {
        edge: &'static str,
        month: u32,
        day: AnchorDay,
        rule: &'static str,
    },
    Table(Vec<Date>),
}

#[derive(Clone)]
enum Sub {
    Months {
        day: u32,
        quarters: Vec<u32>,
    },
    Pattern {
        periods: Vec<u32>,
        quarters: Vec<u32>,
        extra: Option<u32>,
        stub: Option<(u32, AnchorDay, &'static str)>,
    },
    Anchored {
        months: Vec<u32>,
        day: AnchorDay,
        rule: &'static str,
        quarters: Vec<u32>,
    },
    Table {
        boundaries: Vec<Date>,
        quarters: Vec<u32>,
    },
}

#[derive(Clone)]
struct Def {
    year: Year,
    starts_on: &'static str,
    sub: Sub,
    special: Option<u32>,
}

fn list<T: ToString>(items: &[T]) -> String {
    if items.is_empty() {
        return "-".into();
    }
    let words: Vec<String> = items.iter().map(T::to_string).collect();
    words.join(",")
}

fn or_none<T: ToString>(x: Option<T>) -> String {
    x.map_or("none".into(), |x| x.to_string())
}

fn day_word(day: AnchorDay) -> String {
    day.map_or("last".into(), |d| d.to_string())
}

fn day_json(day: AnchorDay) -> Value {
    day.map_or(json!("last"), |d| json!(d))
}

fn iso(dates: &[Date]) -> Vec<String> {
    dates.iter().map(Date::to_string).collect()
}

impl Year {
    fn json(&self) -> Value {
        match self {
            Year::Fixed { month, day, short } => {
                let mut year = json!({"type": "fixed_date", "start": {"month": month, "day": day}});
                if let Some(policy) = short {
                    year["short_month"] = json!(policy);
                }
                year
            }
            Year::Week {
                edge,
                month,
                day,
                rule,
            } => json!({"type": "week_based", "anchor":
                {"edge": edge, "month": month, "day": day_json(*day), "rule": rule}}),
            Year::Table(b) => json!({"type": "table", "boundaries": iso(b)}),
        }
    }
}

impl Def {
    /// The words the model reads.
    fn words(&self) -> String {
        let year = match &self.year {
            Year::Fixed { month, day, short } => format!("fixed {month} {day} {}", or_none(*short)),
            Year::Week {
                edge,
                month,
                day,
                rule,
            } => format!("week {edge} {month} {} {rule}", day_word(*day)),
            Year::Table(b) => format!("table {}", list(b)),
        };
        let sub = match &self.sub {
            Sub::Months { day, quarters } => format!("months {day} {}", list(quarters)),
            Sub::Pattern {
                periods,
                quarters,
                extra,
                stub,
            } => {
                let stub = stub.map(|(m, d, rule)| format!("{m} {} {rule}", day_word(d)));
                format!(
                    "pattern {} {} {} {}",
                    list(periods),
                    list(quarters),
                    or_none(*extra),
                    or_none(stub)
                )
            }
            Sub::Anchored {
                months,
                day,
                rule,
                quarters,
            } => format!(
                "anchored {} {} {rule} {}",
                list(months),
                day_word(*day),
                list(quarters)
            ),
            Sub::Table {
                boundaries,
                quarters,
            } => format!("table {} {}", list(boundaries), list(quarters)),
        };
        format!("{year} {} {sub} {}", self.starts_on, or_none(self.special))
    }

    fn json(&self, year_number: &str) -> Value {
        let mut sub = match &self.sub {
            Sub::Months { day, quarters } => {
                json!({"type": "calendar_months", "month_start_day": day, "quarters": quarters})
            }
            Sub::Pattern {
                periods,
                quarters,
                extra,
                stub,
            } => {
                let mut sub =
                    json!({"type": "week_pattern", "periods": periods, "quarters": quarters});
                if let Some(period) = extra {
                    sub["extra_week"] = json!({"period": period});
                }
                if let Some((month, day, rule)) = stub {
                    sub["stub"] = json!({"absorb": "first_and_last", "anchor":
                        {"month": month, "day": day_json(*day), "rule": rule}});
                }
                sub
            }
            Sub::Anchored {
                months,
                day,
                rule,
                quarters,
            } => json!({"type": "anchored", "months": months, "quarters": quarters,
                "anchor": {"day": day_json(*day), "rule": rule}}),
            Sub::Table {
                boundaries,
                quarters,
            } => json!({"type": "table", "boundaries": iso(boundaries), "quarters": quarters}),
        };
        if let Some(n) = self.special {
            sub["special_periods"] = json!(n);
        }
        json!({
            "spec_version": 1,
            "year": self.year.json(),
            "week": {"starts_on": self.starts_on, "numbering": "contains_start"},
            "subdivision": sub,
            "naming": naming(year_number)
        })
    }

    /// Builds the calendar with the first year numbering that validation
    /// accepts. `Ok(None)` when it refuses all three for the numbering alone:
    /// numbering is checked last, so the blocks that the model covers are valid.
    fn calendar(&self) -> Result<Option<FiscalCalendar>, Errors> {
        for rule in ["start", "end", "majority"] {
            match FiscalCalendar::from_json(&self.json(rule).to_string()) {
                Ok(cal) => return Ok(Some(cal)),
                Err(errors) => {
                    let numbering = errors.as_slice().iter().all(|e| {
                        matches!(
                            e.code,
                            ErrorCode::YearNumberCollision | ErrorCode::MajorityTie
                        )
                    });
                    if !numbering {
                        return Err(errors);
                    }
                }
            }
        }
        Ok(None)
    }
}

/// `count` periods in one to four quarters.
fn quarters(rng: &mut Rng, count: u32) -> Vec<u32> {
    let parts = rng.range(1, count.min(4));
    compose(rng, count, parts)
}

/// Mostly none, otherwise 1 to 4.
fn special(rng: &mut Rng) -> Option<u32> {
    (rng.below(3) == 0).then(|| rng.range(1, 4))
}

/// The weeks of 4, 12 or 13 periods: a usual pattern or any split of 52 weeks.
fn pattern(rng: &mut Rng) -> Vec<u32> {
    if rng.below(2) == 0 {
        rng.pick(&[P454.to_vec(), P445.to_vec(), vec![4; 13], vec![13; 4]])
    } else {
        let count = rng.pick(&[4, 12, 13]);
        compose(rng, 52, count)
    }
}

fn week_pattern(rng: &mut Rng) -> Sub {
    let periods = pattern(rng);
    let count = periods.len() as u32;
    Sub::Pattern {
        quarters: quarters(rng, count),
        extra: Some(rng.range(1, count)),
        stub: None,
        periods,
    }
}

/// Every `fixed_date` year, with fiscal months: 12 months, days 1 to 31 with
/// each `short_month` where it applies, and 7 week starts.
fn fixed_definitions(rng: &mut Rng) -> Vec<Def> {
    let mut out = Vec::new();
    for starts_on in WEEKDAYS {
        for month in 1..=12 {
            for day in 1..=31 {
                let shorts: &[Option<&str>] = if day < 29 {
                    &[None]
                } else {
                    &[Some("clamp"), Some("next")]
                };
                for &short in shorts {
                    out.push(Def {
                        year: Year::Fixed { month, day, short },
                        starts_on,
                        sub: Sub::Months {
                            day,
                            quarters: quarters(rng, 12),
                        },
                        special: special(rng),
                    });
                }
            }
        }
    }
    out
}

/// Every `week_based` year, with a week pattern: 12 months, 29 days, 7 week
/// starts, 2 edges and 3 rules.
fn week_definitions(rng: &mut Rng) -> Vec<Def> {
    let mut out = Vec::new();
    for starts_on in WEEKDAYS {
        for month in 1..=12 {
            for day in (1..=28).map(Some).chain([None]) {
                for edge in ["end", "start"] {
                    for rule in RULES {
                        out.push(Def {
                            year: Year::Week {
                                edge,
                                month,
                                day,
                                rule,
                            },
                            starts_on,
                            sub: week_pattern(rng),
                            special: special(rng),
                        });
                    }
                }
            }
        }
    }
    out
}

fn fixed_year(rng: &mut Rng) -> Year {
    let day = rng.range(1, 31);
    Year::Fixed {
        month: rng.range(1, 12),
        day,
        short: (day > 28).then(|| rng.pick(&["clamp", "next"])),
    }
}

fn anchor_day(rng: &mut Rng) -> AnchorDay {
    (rng.below(3) > 0).then(|| rng.range(1, 28))
}

fn week_year(rng: &mut Rng) -> Year {
    Year::Week {
        edge: rng.pick(&["end", "start"]),
        month: rng.range(1, 12),
        day: anchor_day(rng),
        rule: rng.pick(&RULES),
    }
}

fn shifted(date: Date, days: i64) -> Date {
    date.checked_add_days(days).unwrap()
}

/// A stub year whose target lies near the end of period 1's nominal length,
/// so that `STUB_OUT_OF_BOUNDS` is close on both sides.
fn stub_definition(rng: &mut Rng) -> Def {
    let year = fixed_year(rng);
    let Year::Fixed { month, day, .. } = year else {
        unreachable!()
    };
    let periods = pattern(rng);
    let off = if rng.below(4) == 0 { 12 } else { 3 };
    let off = rng.below(2 * off + 1) as i64 - off as i64;
    let start = Date::from_ymd(2001, month, day.min(28)).unwrap();
    let (_, target_month, target_day) = shifted(start, i64::from(7 * periods[0]) + off).ymd();
    let last = target_day > 28 || rng.below(6) == 0;
    Def {
        year,
        starts_on: rng.pick(&WEEKDAYS),
        sub: Sub::Pattern {
            quarters: quarters(rng, periods.len() as u32),
            extra: None,
            stub: Some((
                target_month,
                (!last).then_some(target_day),
                rng.pick(&RULES),
            )),
            periods,
        },
        special: special(rng),
    }
}

/// An `anchored` subdivision whose last period ends by the same rule as the
/// year, or, in some definitions, by a rule that differs a little, which is a
/// `RULE_CONFLICT` in some or all years.
fn anchored_definition(rng: &mut Rng) -> Def {
    let (day, rule) = (anchor_day(rng), rng.pick(&RULES));
    let year_end = rng.range(1, 12);
    let (count, step) = rng.pick(&[(12, 1), (4, 3)]);
    let mut months: Vec<u32> = (1..=count)
        .map(|k| (year_end + step * k - 1) % 12 + 1)
        .collect();
    // A year that starts on the day after the last period's anchor date.
    let (mut edge, mut month, mut year_day) = ("start", year_end, day);
    match day {
        Some(d) if d < 28 => year_day = Some(d + 1),
        None => (month, year_day) = (year_end % 12 + 1, Some(1)),
        Some(_) => edge = "end",
    }
    if rng.below(2) == 0 {
        (edge, month, year_day) = ("end", year_end, day);
    }
    let mut year_rule = rule;
    match rng.below(9) {
        0 => year_day = year_day.map(|d| d % 28 + 1),
        1 => year_rule = rng.pick(&RULES),
        2 => {
            let i = rng.below(months.len());
            months[i] = rng.range(1, 12);
        }
        _ => {}
    }
    Def {
        year: Year::Week {
            edge,
            month,
            day: year_day,
            rule: year_rule,
        },
        starts_on: rng.pick(&WEEKDAYS),
        sub: Sub::Anchored {
            quarters: quarters(rng, count),
            months,
            day,
            rule,
        },
        special: special(rng),
    }
}

/// A `table` subdivision that splits each of the years between consecutive
/// `starts` into the same number of periods, up to 13 or as many as fit.
fn table_subdivision(rng: &mut Rng, starts: &[Date]) -> Sub {
    let days = |w: &[Date]| w[0].days_until(w[1]) as u32;
    let shortest = starts.windows(2).map(days).min().unwrap();
    let count = rng.range(1, shortest.min(13));
    let mut boundaries = vec![starts[0]];
    for w in starts.windows(2) {
        for length in compose(rng, days(w), count) {
            boundaries.push(shifted(*boundaries.last().unwrap(), i64::from(length)));
        }
    }
    Sub::Table {
        boundaries,
        quarters: quarters(rng, count),
    }
}

/// A table of one to seven years. Their lengths are near a calendar year, or
/// anything from a day to two years with one start in each calendar year, or
/// by turns under a fortnight and near two years, or anything at all.
fn table_definition(rng: &mut Rng) -> Def {
    let style = rng.below(4);
    let count = rng.range(1, 7) as i32;
    let first = match rng.below(8) {
        0 => 1,
        1 => 9990,
        _ => rng.range(2, 9989) as i32,
    };
    let january = |y: i32| Date::from_ymd(y, 1, 1).unwrap();
    let mut starts = vec![shifted(january(first), rng.range(1, 364).into())];
    for k in 1..=count {
        let last = *starts.last().unwrap();
        starts.push(match style {
            0 => shifted(last, rng.range(300, 420).into()),
            1 => shifted(january(first + k), rng.below(365) as i64),
            2 if k % 2 == 1 => shifted(january(first + k), rng.below(7) as i64),
            2 => shifted(january(first + k + 1), -(rng.range(1, 6) as i64)),
            _ => shifted(last, rng.pick(&[1, 6, 40, 200, 400])),
        });
    }
    if style == 2 {
        starts[0] = shifted(january(first + 1), -(rng.range(1, 6) as i64));
    }
    // Now and then a last year of under a week, or the ends of the range.
    if rng.below(4) == 0 {
        starts[count as usize] = shifted(starts[count as usize - 1], rng.range(1, 6).into());
    }
    if first == 1 {
        starts[0] = d("0001-01-02");
    }
    if first == 9990 {
        starts[count as usize] = Date::MAX;
    }
    // The periods cover all of the years or a run of them.
    let (mut from, mut to) = (0, starts.len());
    if rng.below(3) == 0 {
        from = rng.below(starts.len() - 1);
        to = from + 2 + rng.below(starts.len() - from - 1);
    }
    Def {
        sub: table_subdivision(rng, &starts[from..to]),
        year: Year::Table(starts),
        starts_on: rng.pick(&WEEKDAYS),
        special: None,
    }
}

/// A `table` subdivision over one to seven years of a rule. The crate gives
/// the year starts: they are inputs here, and the model must agree with them.
fn table_in_rule_definition(rng: &mut Rng, year: impl Fn(&mut Rng) -> Year) -> Def {
    loop {
        let mut def = Def {
            year: year(rng),
            starts_on: rng.pick(&WEEKDAYS),
            sub: week_pattern(rng),
            special: None,
        };
        if let Year::Fixed { day, .. } = def.year {
            def.sub = Sub::Months {
                day,
                quarters: vec![12],
            };
        }
        let Some(cal) = def.calendar().unwrap() else {
            continue;
        };
        let count = rng.range(1, 7) as usize;
        let from = match rng.below(8) {
            0 => outermost(&cal, d("0003-07-01"), false).year.start,
            1 => {
                let last = outermost(&cal, d("9997-07-01"), true).year.start;
                shifted(last, -366 * (count as i64 - 1))
            }
            _ => random_date(rng, d("0003-07-01"), d("9980-07-01")),
        };
        let mut starts = vec![cal.locate(from).unwrap().year.start];
        while starts.len() <= count {
            match cal.locate(*starts.last().unwrap()) {
                Ok(loc) => starts.push(loc.year.end_exclusive),
                Err(_) => break,
            }
        }
        def.sub = table_subdivision(rng, &starts);
        return def;
    }
}

/// Changes one thing in a definition. The result is usually invalid; the two
/// sides decide. `other` is a subdivision made for a different definition.
fn mutate(rng: &mut Rng, def: &mut Def, other: &Sub) {
    match rng.below(7) {
        0 => match &mut def.year {
            Year::Fixed { month, day, short } => match rng.below(3) {
                0 => *month = rng.pick(&[0, 13]),
                1 => *day = rng.pick(&[0, 32, *day % 31 + 1]),
                _ => *short = rng.pick(&[None, Some("clamp"), Some("next")]),
            },
            Year::Week { month, day, .. } => match rng.below(2) {
                0 => *month = rng.pick(&[0, 13]),
                _ => *day = rng.pick(&[Some(0), Some(29)]),
            },
            Year::Table(b) => mutate_table(rng, b),
        },
        1 => def.special = rng.pick(&[Some(0), Some(1), Some(5)]),
        2 => def.sub = other.clone(),
        3 => {
            let (Sub::Months { quarters, .. }
            | Sub::Pattern { quarters, .. }
            | Sub::Anchored { quarters, .. }
            | Sub::Table { quarters, .. }) = &mut def.sub;
            mutate_sizes(rng, quarters);
        }
        _ => match &mut def.sub {
            Sub::Months { day, .. } => *day = rng.pick(&[0, *day % 31 + 1]),
            Sub::Pattern {
                periods,
                extra,
                stub,
                ..
            } => match rng.below(4) {
                0 => mutate_sizes(rng, periods),
                1 => *extra = rng.pick(&[None, Some(0), Some(1), Some(periods.len() as u32 + 1)]),
                2 => *stub = rng.pick(&[None, Some((4, Some(1), "nearest"))]),
                _ => {
                    if let Some((month, day, _)) = stub {
                        (*month, *day) = rng.pick(&[(0, None), (13, None), (*month, Some(29))]);
                    }
                }
            },
            Sub::Anchored { months, day, .. } => match rng.below(3) {
                0 => {
                    months.pop();
                }
                1 => {
                    let i = rng.below(months.len());
                    months[i] = rng.range(0, 13);
                }
                _ => *day = rng.pick(&[Some(0), Some(29), Some(28), None]),
            },
            Sub::Table { boundaries, .. } => mutate_table(rng, boundaries),
        },
    }
}

fn mutate_sizes(rng: &mut Rng, sizes: &mut Vec<u32>) {
    let i = rng.below(sizes.len());
    match rng.below(4) {
        0 => sizes[i] += 1,
        1 => sizes[i] -= 1,
        2 => {
            sizes.remove(i);
        }
        _ => sizes.push(1),
    }
}

/// Moves, removes, repeats, adds or swaps an entry, so that the table no
/// longer tiles its years or no longer increases.
fn mutate_table(rng: &mut Rng, entries: &mut Vec<Date>) {
    let i = rng.below(entries.len());
    let near = entries[i]
        .checked_add_days(rng.pick(&[-1, 1]))
        .unwrap_or(entries[i]);
    match rng.below(6) {
        0 => {
            entries.remove(i);
        }
        1 => entries.swap(i, 0),
        2 => entries.insert(i, entries[i]),
        3 => entries.insert(i + usize::from(near > entries[i]), near),
        4 => entries[0] = Date::MIN,
        _ => entries[i] = near,
    }
}

/// `n` of the definitions, drawn without replacement.
fn sample(rng: &mut Rng, mut all: Vec<Def>, n: usize) -> Vec<Def> {
    for i in 0..n {
        let j = i + rng.below(all.len() - i);
        all.swap(i, j);
    }
    all.truncate(n);
    all
}

/// A date from `lo` to the day before `hi`.
fn random_date(rng: &mut Rng, lo: Date, hi: Date) -> Date {
    shifted(lo, rng.below(lo.days_until(hi) as usize) as i64)
}

/// The days where mistakes show around the fiscal year of `loc`: its first and
/// last days and the days beyond them, the ends of its first and last weeks,
/// and the ends of its first and last periods and of two others.
fn edges(rng: &mut Rng, cal: &FiscalCalendar, loc: &Location, dates: &mut BTreeSet<Date>) {
    let (start, end) = (loc.year.start, loc.year.end_exclusive);
    let mut around = |d: Date| {
        dates.extend([d.checked_add_days(-1), Some(d)].into_iter().flatten());
    };
    around(start);
    around(end);
    let first = cal.locate(start).unwrap();
    let last = cal.locate(loc.year.last_day()).unwrap();
    around(first.week.end_exclusive);
    around(last.week.start);
    around(first.period.end_exclusive);
    around(last.period.start);
    let periods = cal.children(&loc.year, Level::Period).unwrap();
    for _ in 0..2 {
        around(rng.pick(&periods).start);
    }
}

/// The first or last supported fiscal year, found by stepping outwards from
/// `from` until the next year is `OUT_OF_RANGE`.
fn outermost(cal: &FiscalCalendar, from: Date, forwards: bool) -> Location {
    let mut loc = cal.locate(from).unwrap();
    loop {
        let next = if forwards {
            Some(loc.year.end_exclusive)
        } else {
            loc.year.start.checked_add_days(-1)
        };
        match next.map(|n| cal.locate(n)) {
            Some(Ok(l)) => loc = l,
            _ => return loc,
        }
    }
}

fn dates(
    rng: &mut Rng,
    def: &Def,
    cal: &FiscalCalendar,
    years: usize,
    random: usize,
) -> BTreeSet<Date> {
    let mut out = BTreeSet::from([Date::MIN, d("0001-01-02"), d("9999-12-30"), Date::MAX]);
    // A day in a supported year near each end.
    let (low, high) = match &def.sub {
        Sub::Table { boundaries, .. } => (boundaries[0], boundaries[0]),
        _ => (d("0003-07-01"), d("9997-07-01")),
    };
    let first = outermost(cal, low, false);
    let last = outermost(cal, high, true);
    edges(rng, cal, &first, &mut out);
    edges(rng, cal, &last, &mut out);
    let (lo, hi) = (first.year.start, last.year.end_exclusive);
    for _ in 0..years {
        let loc = cal.locate(random_date(rng, lo, hi)).unwrap();
        edges(rng, cal, &loc, &mut out);
    }
    out.extend((0..random).map(|_| random_date(rng, lo, hi)));
    out
}

fn answer(cal: &FiscalCalendar, date: Date) -> String {
    let l = match cal.locate(date) {
        Ok(l) => l,
        Err(e) => {
            assert_eq!(e.code, ErrorCode::OutOfRange, "{e}");
            return "OUT_OF_RANGE".into();
        }
    };
    let mut out = format!("{} {}", l.year.start, l.year.end_exclusive);
    let mut add = |p: &fiscalclock::Period| {
        let bounds = format!(" {} {} {}", p.index.unwrap(), p.start, p.end_exclusive);
        out.push_str(&bounds);
    };
    add(&l.week);
    add(&l.period);
    // The periods after the one that holds the year's last day.
    let regular = cal.locate(l.year.last_day()).unwrap().period.index.unwrap();
    for k in regular + 1.. {
        match cal.period(Level::Period, l.year.year, Some(k)) {
            Ok(p) => add(&p),
            Err(e) => {
                assert_eq!(e.code, ErrorCode::PeriodNotFound, "{e}");
                break;
            }
        }
    }
    out
}

/// Fails on any difference between the two lists of answered queries, naming
/// three of them in each of the ten definitions with the fewest letters.
fn compare(core: &[String], model: &[&str]) -> Result<(), String> {
    let mut differences: BTreeMap<(usize, &str), Vec<String>> = BTreeMap::new();
    let mut definition = "";
    for (c, m) in core.iter().zip(model) {
        if c.starts_with("definition ") {
            definition = c;
        }
        if c != m {
            differences
                .entry((definition.len(), definition))
                .or_default()
                .push(format!("  core:  {c}\n  model: {m}"));
        }
    }
    if differences.is_empty() && core.len() == model.len() {
        return Ok(());
    }
    let mut report = format!(
        "{} of {} queries differ, in {} definitions, and the model answered {}",
        differences.values().map(Vec::len).sum::<usize>(),
        core.len(),
        differences.len(),
        model.len(),
    );
    for ((_, definition), lines) in differences.iter().take(10) {
        report += &format!("\n{definition}\n{}", lines[..lines.len().min(3)].join("\n"));
    }
    Err(report)
}

#[test]
#[ignore = "needs the Lean executable; .github/workflows/lean.yml runs it"]
fn the_core_agrees_with_the_lean_model() {
    let bin = std::env::var("LEAN_COMPARE_BIN").expect("set LEAN_COMPARE_BIN");
    let large = std::env::var("LEAN_COMPARE_LARGE").is_ok_and(|v| v == "1");
    let mut rng = Rng::new(SEED);
    let rng = &mut rng;
    let (mut fixed, mut week) = (fixed_definitions(rng), week_definitions(rng));
    let (years, random, scale) = if large {
        (6, 12, 10)
    } else {
        fixed = sample(rng, fixed, 400);
        week = sample(rng, week, 800);
        (4, 10, 1)
    };
    let mut kinds = vec![
        ("fixed_date with calendar_months", fixed),
        ("week_based with week_pattern", week),
    ];
    let mut add = |name, count: usize, make: &mut dyn FnMut() -> Def| {
        kinds.push((name, (0..count * scale).map(|_| make()).collect()));
    };
    add("stub years", 200, &mut || stub_definition(rng));
    add("week_based with anchored", 200, &mut || {
        anchored_definition(rng)
    });
    add("table years", 300, &mut || table_definition(rng));
    add("fixed_date with table", 100, &mut || {
        table_in_rule_definition(rng, fixed_year)
    });
    add("week_based with table", 100, &mut || {
        table_in_rule_definition(rng, week_year)
    });
    let changed = (0..800 * scale)
        .map(|_| {
            let kind = rng.below(kinds.len());
            let mut def = rng.pick(&kinds[kind].1);
            let other = rng.below(kinds.len());
            let other = rng.pick(&kinds[other].1).sub;
            mutate(rng, &mut def, &other);
            def
        })
        .collect();
    kinds.push(("one of these with one change", changed));

    let mut core = Vec::new();
    let mut queries = String::new();
    let mut ask = |query: String, answer: String| {
        queries.push_str(&query);
        queries.push('\n');
        core.push(format!("{query} {answer}"));
    };
    let mut refusals: BTreeMap<String, usize> = BTreeMap::new();
    let (mut short, mut out_of_range) = (0, 0);
    println!("seed {SEED:#x}, large: {large}");
    for (i, (name, defs)) in kinds.iter().enumerate() {
        let (mut accepted, mut unnumbered, mut refused) = (0, 0, 0);
        for def in defs {
            let words = def.words();
            let query = format!("definition {words}");
            match def.calendar() {
                Ok(Some(cal)) => {
                    accepted += 1;
                    ask(query, "VALID".into());
                    for date in dates(rng, def, &cal, years, random) {
                        let answer = answer(&cal, date);
                        out_of_range += usize::from(answer == "OUT_OF_RANGE");
                        short += usize::from(cal.locate(date).is_ok_and(|l| l.year.days < 7));
                        ask(date.to_string(), answer);
                    }
                }
                Ok(None) => {
                    unnumbered += 1;
                    ask(query, "VALID".into());
                    if i < 2 {
                        println!("no year_number fits: {words}");
                    }
                }
                Err(errors) => {
                    refused += 1;
                    ask(query, "INVALID".into());
                    let codes: BTreeSet<String> = errors
                        .as_slice()
                        .iter()
                        .map(|e| format!("{:?}", e.code))
                        .collect();
                    for code in codes {
                        *refusals.entry(code).or_default() += 1;
                    }
                }
            }
        }
        println!(
            "{name}: {} definitions, {accepted} accepted, {unnumbered} refused only for every \
             year_number (no dates compared), {refused} refused",
            defs.len()
        );
        if i < 2 {
            assert_eq!(refused, 0, "{name}");
        }
        assert!(accepted * 20 >= defs.len(), "{name}: too few accepted");
    }
    println!(
        "{} queries, {out_of_range} of them OUT_OF_RANGE and {short} in a fiscal year shorter \
         than a week; refusals by error code: {refusals:?}",
        core.len()
    );
    assert!(short > 0);
    for code in [
        ErrorCode::StubOutOfBounds,
        ErrorCode::RuleConflict,
        ErrorCode::SubdivisionYearMismatch,
        ErrorCode::QuartersSumMismatch,
        ErrorCode::TableNotIncreasing,
        ErrorCode::UnsupportedCombination,
    ] {
        assert!(refusals.contains_key(&format!("{code:?}")), "no {code:?}");
    }

    let path = concat!(env!("CARGO_TARGET_TMPDIR"), "/lean-queries.txt");
    std::fs::write(path, queries).unwrap();
    let out = Command::new(bin)
        .stdin(File::open(path).unwrap())
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let text = String::from_utf8(out.stdout).unwrap();
    let model: Vec<&str> = text.lines().collect();
    if let Err(report) = compare(&core, &model) {
        panic!("{report}");
    }

    // Negative control: altering any one word of the model's answer about a
    // definition, or about a date in a year with a special period, must make
    // the comparison fail.
    let special = model
        .iter()
        .position(|l| !l.starts_with("definition ") && l.split(' ').count() > 9)
        .unwrap();
    for (line, first) in [(0, model[0].split(' ').count() - 1), (special, 1)] {
        let words: Vec<&str> = model[line].split(' ').collect();
        for word in first..words.len() {
            let mut altered: Vec<String> = words.iter().map(|w| w.to_string()).collect();
            let last = altered[word].pop().unwrap();
            altered[word].push(if last == '1' { '2' } else { '1' });
            let altered = altered.join(" ");
            let mut all = model.clone();
            all[line] = &altered;
            let report = compare(&core, &all).unwrap_err();
            println!("negative control failed as expected: {report}");
        }
    }
}
