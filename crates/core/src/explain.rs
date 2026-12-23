// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::Write;

use crate::calendar::{FiscalCalendar, Level, Period};
use crate::date::{Date, month_name};
use crate::definition::{
    AnchorDay, Edge, Rule, Scheme, ShortMonth, Structure, TransitionSubdivision, YearNumber,
    YearRule,
};
use crate::error::Error;
use crate::timeline::{Division, Source, nth_size};

/// The rule trace behind [`FiscalCalendar::locate`] for one date.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Explanation {
    /// The date explained.
    pub date: Date,
    /// One step per level, from the year down to the week.
    pub steps: Vec<Step>,
}

/// One step of an [`Explanation`].
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Step {
    /// The level this step decides.
    pub level: Level,
    /// The rule from the definition that applies.
    pub rule: String,
    /// What the rule gives for the date.
    pub result: String,
}

fn span(p: &Period) -> String {
    let mut s = format!("{} to {} ({} days", p.start, p.last_day(), p.days);
    if let Some(w) = p.weeks {
        let _ = write!(s, ", {w} weeks");
    }
    if p.has_extra_week {
        s.push_str(if p.level == Level::Week {
            ", the extra week"
        } else {
            ", including the extra week"
        });
    }
    s.push(')');
    s
}

impl FiscalCalendar {
    /// Explains, level by level, why `date` falls where [`FiscalCalendar::locate`] says.
    ///
    /// The wording of each step is for people and may change in any release.
    ///
    /// # Errors
    ///
    /// `OUT_OF_RANGE` at `date` when the fiscal year containing `date` is outside
    /// the supported range.
    pub fn explain(&self, date: Date) -> Result<Explanation, Error> {
        let (fy, loc) = self.locate_in(date, "date")?;
        let ws = self.def.week_start;
        let scheme = self.default_scheme();
        let naming = format!(
            "; scheme \"{}\" numbers it by {}",
            scheme.name,
            numbering(scheme)
        );
        let year_rule = match fy.source {
            Source::Transition(i) => format!(
                "exceptions.history[{i}].transition makes {} to {} one fiscal year, between two rules{naming}",
                fy.start,
                fy.end.add(-1)
            ),
            Source::TopLevel => {
                let rule = self.year_rule(&self.def.structure);
                match self.def.history.first() {
                    None => format!("{rule}{naming}"),
                    Some(change) => format!(
                        "until {}, the top-level rule applies: {rule}{naming}",
                        change.change_point().add(-1)
                    ),
                }
            }
            Source::History(i) => {
                let change = &self.def.history[i];
                format!(
                    "from {}, exceptions.history[{i}] applies: {}{naming}",
                    change.from,
                    self.year_rule(&change.structure)
                )
            }
        };
        let k = loc.period.index.unwrap_or(1);
        let (period_rule, week_rule) = match fy.division {
            Division::Months {
                first,
                day,
                short_month,
            } => {
                let policy = short_month_policy(short_month);
                let month = (first + k as i32 - 1).rem_euclid(12) as u32 + 1;
                (
                    format!(
                        "period {k} starts on day {day} of {}{policy} and ends the day before the next period starts",
                        month_name(month)
                    ),
                    format!(
                        "weeks start on {}; week 1 runs from the fiscal year's first day to the day before the next {}",
                        ws.title(),
                        ws.title()
                    ),
                )
            }
            Division::Weeks {
                week_totals,
                extra_period,
                has_extra,
            } => {
                let base = nth_size(week_totals, k);
                let extra = match (extra_period == Some(k), has_extra) {
                    (true, true) => " plus the extra week as its last week",
                    (true, false) => ", and gains the extra week in a 53-week year",
                    (false, _) => "",
                };
                (
                    format!("period {k} has {base} weeks{extra}"),
                    format!(
                        "weeks start on {}; week 1 starts on the fiscal year's first day",
                        ws.title()
                    ),
                )
            }
            Division::Stub { week_totals, .. } => {
                let base = nth_size(week_totals, k);
                let n = fy.count(Level::Period);
                let period = if k == 1 {
                    format!(
                        "period 1 runs from the fiscal year's first day to the anchor date that subdivision.stub gives, nominally {base} weeks"
                    )
                } else if k == n {
                    format!(
                        "period {k} runs from the end of period {} to the fiscal year's last day, nominally {base} weeks",
                        k - 1
                    )
                } else {
                    format!("period {k} has {base} weeks")
                };
                (
                    period,
                    format!(
                        "weeks start on {}; week 1 runs from the fiscal year's first day to the day before the next {}",
                        ws.title(),
                        ws.title()
                    ),
                )
            }
            Division::Anchored { .. } => {
                let rule = match fy.source {
                    Source::History(i) => &self.def.history[i].structure,
                    _ => &self.def.structure,
                };
                let period = match rule {
                    Structure::Anchored(a) => {
                        let month = a.months[k as usize - 1];
                        let choice =
                            self.anchor_choice(month, a.anchor_day, a.anchor_rule, Edge::End);
                        let from = if k == 1 {
                            String::from("the fiscal year's first day")
                        } else {
                            format!("the day after period {} ends", k - 1)
                        };
                        format!("period {k} runs from {from} to {choice}, by subdivision.anchor")
                    }
                    _ => format!("period {k} ends where subdivision.anchor puts it"),
                };
                (
                    period,
                    format!(
                        "weeks start on {}; week 1 starts on the fiscal year's first day",
                        ws.title()
                    ),
                )
            }
            Division::Table { .. } => (
                format!("period {k} starts on the day subdivision.boundaries lists for it"),
                format!(
                    "weeks start on {}; week 1 runs from the fiscal year's first day to the day before the next {}",
                    ws.title(),
                    ws.title()
                ),
            ),
        };
        let q = loc.quarter.index.unwrap_or(1);
        let (first, last) = fy.quarter_periods(q);
        let steps = alloc::vec![
            Step {
                level: Level::Year,
                rule: year_rule,
                result: format!("fiscal year {} runs {}", loc.year.year, span(&loc.year)),
            },
            Step {
                level: Level::Quarter,
                rule: if first == last {
                    format!("quarter {q} is period {first}")
                } else {
                    format!("quarter {q} is periods {first} to {last}")
                },
                result: format!("quarter {q} runs {}", span(&loc.quarter)),
            },
            Step {
                level: Level::Period,
                rule: period_rule,
                result: format!("period {k} runs {}", span(&loc.period)),
            },
            Step {
                level: Level::Week,
                rule: week_rule,
                result: format!(
                    "week {} runs {}; {date} is day {} of the week",
                    loc.week.index.unwrap_or(1),
                    span(&loc.week),
                    loc.day_of_week
                ),
            },
        ];
        Ok(Explanation { date, steps })
    }

    /// One paragraph of plain English that states the whole definition, so that
    /// a person can confirm it.
    ///
    /// The wording is for people and may change in any release.
    pub fn describe(&self) -> String {
        let history = &self.def.history;
        let rule = self.describe_rule(&self.def.structure);
        let mut out = match history.first() {
            None => format!("The{}", rule.strip_prefix("the").unwrap_or(&rule)),
            Some(c) => format!("Until {}, {rule}", c.change_point().add(-1)),
        };
        for c in history {
            if let Some(t) = &c.transition {
                let (split, quarters) = match &t.subdivision {
                    TransitionSubdivision::CalendarMonths {
                        month_start_day,
                        quarters,
                    } => (
                        format!(
                            "{} monthly periods, each starting on day {month_start_day} of a month",
                            quarters.iter().sum::<u32>()
                        ),
                        quarters,
                    ),
                    TransitionSubdivision::WeekPattern { periods, quarters } => (
                        format!("{} periods of {} weeks", periods.len(), list(periods)),
                        quarters,
                    ),
                };
                let _ = write!(
                    out,
                    " {} to {} is one transition fiscal year of {split}, in quarters of {} periods.",
                    t.start,
                    c.from.add(-1),
                    list(quarters)
                );
            }
            let _ = write!(
                out,
                " From {}, {}",
                c.from,
                self.describe_rule(&c.structure)
            );
        }
        let ws = self.def.week_start.title();
        let _ = write!(
            out,
            " Weeks start on {ws}; week 1 starts on the fiscal year's first day, even when that is not a {ws}."
        );
        // The labels are shown for one year: a recent one, or the first of a
        // calendar that does not cover it.
        let example = self
            .timeline
            .year_at(Date::civil(2024, 7, 1))
            .or_else(|| self.timeline.years().next());
        for (i, s) in self.def.schemes.iter().enumerate() {
            let default = if i == self.def.default_scheme && self.def.schemes.len() > 1 {
                " (the default)"
            } else {
                ""
            };
            let _ = write!(
                out,
                " Scheme \"{}\"{default} numbers each fiscal year by {}",
                s.name,
                numbering(s)
            );
            if let Some(fy) = &example {
                let _ = write!(
                    out,
                    "; for example, for the fiscal year from {} to {}",
                    fy.start,
                    fy.end.add(-1)
                );
                for level in Level::ALL {
                    let Some(t) = &s.templates[level.index()] else {
                        continue;
                    };
                    let (name, index) = match level {
                        Level::Year => ("the year", None),
                        Level::Quarter => ("its first quarter", Some(1)),
                        Level::Period => ("its first period", Some(1)),
                        Level::Week => ("its first week", Some(1)),
                    };
                    // A year without a label, such as one before the first
                    // era, shows the template instead.
                    let label = self
                        .format(&self.make(level, fy, index), Some(&s.name))
                        .unwrap_or_else(|_| t.source.clone());
                    let _ = write!(out, ", {name} is \"{label}\"");
                }
            }
            out.push('.');
        }
        out
    }

    /// The sentences that state one rule, starting with "the fiscal year".
    fn describe_rule(&self, rule: &Structure) -> String {
        let (periods, quarters) = match rule {
            Structure::FixedDate(f) => (
                format!(
                    "12 monthly periods, each starting on day {} of a month{}",
                    f.day,
                    short_month_policy(f.short_month)
                ),
                &f.quarters,
            ),
            Structure::WeekBased(w) => (
                format!(
                    "52 weeks in {} periods of {} weeks, or 53 weeks, when period {} has one more week",
                    w.periods.len(),
                    list(&w.periods),
                    w.extra_period
                ),
                &w.quarters,
            ),
            Structure::Stub(s) => {
                let n = s.periods.len();
                (
                    format!(
                        "{n} periods of {} weeks, except that period 1 ends on {} and periods 1 and {n} absorb the partial weeks at the ends of the year",
                        list(&s.periods),
                        self.anchor_choice(s.anchor_month, s.anchor_day, s.anchor_rule, Edge::End)
                    ),
                    &s.quarters,
                )
            }
            Structure::Anchored(a) => {
                let ends = a
                    .months
                    .iter()
                    .map(|&m| self.anchor_choice(m, a.anchor_day, a.anchor_rule, Edge::End))
                    .collect::<Vec<_>>()
                    .join(", ");
                (
                    format!("{} periods, which end in turn on {ends}", a.months.len()),
                    &a.quarters,
                )
            }
            Structure::Tabled(t) => (
                format!(
                    "{} periods, whose dates are listed one by one",
                    t.quarters.iter().sum::<u32>()
                ),
                &t.quarters,
            ),
        };
        let mut out = format!(
            "{}. It has {periods}. Its quarters have {} periods.",
            self.year_rule(rule),
            list(quarters)
        );
        let special = rule.special_periods();
        if special > 0 {
            let _ = write!(
                out,
                " After the last period it has {special} special periods, which hold no days."
            );
        }
        out
    }

    /// How a regime's rule bounds its fiscal years.
    fn year_rule(&self, rule: &Structure) -> String {
        match rule {
            Structure::FixedDate(f) => fixed_rule(f.month, f.day, f.short_month),
            Structure::Stub(s) => fixed_rule(s.month, s.day, s.short_month),
            Structure::WeekBased(w) => self.week_rule((w.edge, w.month, w.day, w.rule)),
            Structure::Anchored(a) => self.week_rule((a.edge, a.month, a.day, a.rule)),
            Structure::Tabled(t) => {
                let year = match &t.year {
                    YearRule::Fixed {
                        month,
                        day,
                        short_month,
                    } => fixed_rule(*month, *day, *short_month),
                    YearRule::Week {
                        edge,
                        month,
                        day,
                        rule,
                    } => self.week_rule((*edge, *month, *day, *rule)),
                    YearRule::Table(_) => {
                        String::from("the fiscal year is listed in year.boundaries")
                    }
                };
                let (first, end) = rule.table_range().unwrap_or((Date::MIN, Date::MIN));
                format!(
                    "{year}, for the fiscal years that subdivision.boundaries lists, {first} to {}",
                    end.add(-1)
                )
            }
        }
    }

    fn week_rule(&self, (edge, month, day, rule): (Edge, u32, AnchorDay, Rule)) -> String {
        let verb = match edge {
            Edge::End => "ends",
            Edge::Start => "starts",
        };
        format!(
            "the fiscal year {verb} on {}",
            self.anchor_choice(month, day, rule, edge)
        )
    }

    /// The weekday an anchor picks, such as "the Saturday nearest 31 January".
    fn anchor_choice(&self, month: u32, day: AnchorDay, rule: Rule, edge: Edge) -> String {
        let ws = self.def.week_start;
        let target = match day {
            AnchorDay::Last => format!("the last day of {}", month_name(month)),
            AnchorDay::Day(d) => format!("{d} {}", month_name(month)),
        };
        let weekday = match edge {
            Edge::End => ws.plus(-1),
            Edge::Start => ws,
        };
        match rule {
            Rule::Last => format!("the last {} on or before {target}", weekday.title()),
            Rule::First => format!("the first {} on or after {target}", weekday.title()),
            Rule::Nearest => format!("the {} nearest {target}", weekday.title()),
        }
    }
}

/// How a scheme numbers a fiscal year.
fn numbering(scheme: &Scheme) -> String {
    let rule = match scheme.year_number {
        YearNumber::Start => "the calendar year of its first day",
        YearNumber::End => "the calendar year of its last day",
        YearNumber::Majority => "the calendar year that holds more than half of its days",
    };
    if scheme.offset == 0 {
        String::from(rule)
    } else {
        format!("{rule} plus {}", scheme.offset)
    }
}

/// `3, 3, 3 and 3`.
fn list(sizes: &[u32]) -> String {
    let mut out = String::new();
    for (i, n) in sizes.iter().enumerate() {
        if i > 0 {
            out.push_str(if i + 1 == sizes.len() { " and " } else { ", " });
        }
        let _ = write!(out, "{n}");
    }
    out
}

fn fixed_rule(month: u32, day: u32, short_month: Option<ShortMonth>) -> String {
    format!(
        "the fiscal year starts on {day} {}{}",
        month_name(month),
        short_month_policy(short_month)
    )
}

/// How a `short_month` policy moves a start day that a month does not have.
fn short_month_policy(short_month: Option<ShortMonth>) -> &'static str {
    match short_month {
        Some(ShortMonth::Clamp) => ", or the month's last day when the month is shorter",
        Some(ShortMonth::Next) => ", or the first day of the next month when the month is shorter",
        None => "",
    }
}
