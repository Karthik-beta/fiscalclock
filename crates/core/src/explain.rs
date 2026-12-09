// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::Write;

use crate::calendar::{FiscalCalendar, Level, Period};
use crate::date::{Date, month_name};
use crate::definition::{AnchorDay, Edge, Rule, ShortMonth, Structure, YearNumber, YearRule};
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
        let numbering = match scheme.year_number {
            YearNumber::Start => "the calendar year of its first day",
            YearNumber::End => "the calendar year of its last day",
            YearNumber::Majority => "the calendar year that holds more than half of its days",
        };
        let offset = if scheme.offset == 0 {
            String::new()
        } else {
            format!(" plus {}", scheme.offset)
        };
        let naming = format!(
            "; scheme \"{}\" numbers it by {numbering}{offset}",
            scheme.name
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
