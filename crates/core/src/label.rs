// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use alloc::format;
use alloc::string::String;
use alloc::vec::Vec;
use core::fmt::Write;

use crate::calendar::Level;

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) enum Part {
    Lit(String),
    Yyyy,
    Yy,
    YyNext,
    YyEnd,
    Q,
    Pp,
    Ww,
    /// `{era}`: the name of the era that labels the fiscal year (ADR-0037).
    Era,
    /// `{era_year}`: the year within that era, unpadded, or the scheme's
    /// `eras.year_one` text for year 1.
    EraYear,
}

/// The era table of a naming scheme (ADR-0037).
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Eras {
    /// The text written for era year 1.
    pub year_one: String,
    /// In order of `first_year`, which strictly increases.
    pub list: Vec<Era>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Era {
    pub name: String,
    /// The scheme's year number whose era year is 1.
    pub year_one: i64,
    /// The first year number the era labels.
    pub first_year: i64,
}

impl Eras {
    /// The era that labels year number `number`: the last whose `first_year`
    /// is on or before it.
    pub fn labelling(&self, number: i64) -> Option<usize> {
        self.list
            .partition_point(|e| e.first_year <= number)
            .checked_sub(1)
    }
}

/// A compiled label template; the source text is kept for the canonical form.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Template {
    pub source: String,
    pub parts: Vec<Part>,
}

impl Template {
    /// Compiles `source` for `level`, or returns why it is invalid. `{era}`
    /// and `{era_year}` are allowed only when the scheme has `eras`.
    pub fn compile(source: &str, level: Level, has_eras: bool) -> Result<Template, String> {
        let mut parts = Vec::new();
        let mut lit = String::new();
        let mut rest = source;
        while let Some(c) = rest.chars().next() {
            match c {
                '{' => {
                    let close = rest
                        .find('}')
                        .ok_or_else(|| String::from("unbalanced brace: '{' is never closed"))?;
                    let name = &rest[1..close];
                    if name.contains('{') {
                        return Err(String::from("unbalanced brace: '{' inside a placeholder"));
                    }
                    let part = match name {
                        "yyyy" => Part::Yyyy,
                        "yy" => Part::Yy,
                        "yy_next" => Part::YyNext,
                        "yy_end" => Part::YyEnd,
                        "q" => Part::Q,
                        "pp" => Part::Pp,
                        "ww" => Part::Ww,
                        "era" => Part::Era,
                        "era_year" => Part::EraYear,
                        _ => return Err(format!("unknown placeholder {{{name}}}")),
                    };
                    if matches!(part, Part::Era | Part::EraYear) && !has_eras {
                        return Err(format!(
                            "placeholder {{{name}}} needs an eras table in the scheme"
                        ));
                    }
                    let allowed = match part {
                        Part::Q => level == Level::Quarter,
                        Part::Pp => level == Level::Period,
                        Part::Ww => level == Level::Week,
                        _ => true,
                    };
                    if !allowed {
                        return Err(format!(
                            "placeholder {{{name}}} is not allowed in a {} template",
                            level.name()
                        ));
                    }
                    if !lit.is_empty() {
                        parts.push(Part::Lit(core::mem::take(&mut lit)));
                    }
                    parts.push(part);
                    rest = &rest[close + 1..];
                }
                '}' => return Err(String::from("unbalanced brace: '}' without '{'")),
                _ => {
                    lit.push(c);
                    rest = &rest[c.len_utf8()..];
                }
            }
        }
        if !lit.is_empty() {
            parts.push(Part::Lit(lit));
        }
        let era = parts.contains(&Part::Era);
        if era != parts.contains(&Part::EraYear) {
            return Err(String::from(
                "{era} and {era_year} are allowed only together",
            ));
        }
        if !era && !parts.iter().any(|p| matches!(p, Part::Yyyy | Part::Yy)) {
            return Err(String::from(
                "the template has no year placeholder: it needs {yyyy}, {yy}, or {era} with {era_year}, and {yy_next} or {yy_end} is not enough",
            ));
        }
        let index = match level {
            Level::Year => None,
            Level::Quarter => Some((Part::Q, "{q}")),
            Level::Period => Some((Part::Pp, "{pp}")),
            Level::Week => Some((Part::Ww, "{ww}")),
        };
        if let Some((part, name)) = index {
            if !parts.contains(&part) {
                return Err(format!(
                    "a {} template must contain {name} so that its labels identify the {}",
                    level.name(),
                    level.name()
                ));
            }
        }
        Ok(Template {
            source: String::from(source),
            parts,
        })
    }

    /// True when the template has `{yy}` but no `{yyyy}`.
    pub fn needs_pivot(&self) -> bool {
        !self.parts.contains(&Part::Yyyy) && self.parts.contains(&Part::Yy)
    }

    /// True when the template has `{era}` and `{era_year}`.
    pub fn has_era(&self) -> bool {
        self.parts.contains(&Part::Era)
    }

    /// Renders the label of a period with `index` in the fiscal year numbered
    /// `year_number` whose last day falls in calendar year `end_year`; `None`
    /// when `{yyyy}` would need a year outside 1–9999. `era` is the scheme's
    /// era table and the era that labels the year; the caller checks that an
    /// era labels it before rendering a template with `{era}`.
    pub fn render(
        &self,
        year_number: i64,
        end_year: i32,
        index: Option<u32>,
        era: Option<(&Eras, usize)>,
    ) -> Option<String> {
        let mut out = String::new();
        for part in &self.parts {
            match part {
                Part::Era => out.push_str(&era?.0.list[era?.1].name),
                Part::EraYear => {
                    let (eras, e) = era?;
                    match year_number - eras.list[e].year_one + 1 {
                        1 => out.push_str(&eras.year_one),
                        n => {
                            let _ = write!(out, "{n}");
                        }
                    }
                }
                Part::Lit(s) => out.push_str(s),
                Part::Yyyy => {
                    if !(1..=9999).contains(&year_number) {
                        return None;
                    }
                    let _ = write!(out, "{year_number:04}");
                }
                Part::Yy => {
                    let _ = write!(out, "{:02}", year_number.rem_euclid(100));
                }
                Part::YyNext => {
                    let _ = write!(out, "{:02}", (year_number + 1).rem_euclid(100));
                }
                Part::YyEnd => {
                    let _ = write!(out, "{:02}", end_year.rem_euclid(100));
                }
                Part::Q => {
                    let _ = write!(out, "{}", index.unwrap_or(0));
                }
                Part::Pp | Part::Ww => {
                    let _ = write!(out, "{:02}", index.unwrap_or(0));
                }
            }
        }
        Some(out)
    }

    /// Every way the whole label matches this template, narrower widths
    /// first. `eras` is the scheme's era table, read by `{era}` and
    /// `{era_year}`.
    pub fn captures(&self, label: &str, eras: Option<&Eras>) -> Vec<Captures> {
        let label = label.as_bytes();
        let mut found = Vec::new();
        let mut pending = alloc::vec![(0, 0, Captures::default())];
        while let Some((part, at, caps)) = pending.pop() {
            let s = &label[at..];
            let Some(first) = self.parts.get(part) else {
                if s.is_empty() {
                    found.push(caps);
                }
                continue;
            };
            let widths: &[usize] = match first {
                Part::Lit(lit) => {
                    if s.starts_with(lit.as_bytes()) {
                        pending.push((part + 1, at + lit.len(), caps));
                    }
                    continue;
                }
                Part::Era => {
                    for (i, e) in eras.map_or(&[][..], |x| &x.list[..]).iter().enumerate() {
                        let mut next = caps;
                        if s.starts_with(e.name.as_bytes()) && set(&mut next.era, i as u32) {
                            pending.push((part + 1, at + e.name.len(), next));
                        }
                    }
                    continue;
                }
                Part::EraYear => {
                    if let Some(x) = eras {
                        let mut next = caps;
                        if s.starts_with(x.year_one.as_bytes()) && set(&mut next.era_year, 1) {
                            pending.push((part + 1, at + x.year_one.len(), next));
                        }
                    }
                    // Unpadded digits: no leading zero, at most 9 digits.
                    if s.first().is_some_and(|&c| c != b'0') {
                        for n in (1..=9).rev() {
                            let Some(value) = digits(s, n) else { continue };
                            let mut next = caps;
                            if set(&mut next.era_year, value) {
                                pending.push((part + 1, at + n, next));
                            }
                        }
                    }
                    continue;
                }
                Part::Yyyy => &[4],
                Part::Q => &[1, 2],
                _ => &[2],
            };
            for &n in widths.iter().rev() {
                let Some(value) = digits(s, n) else { continue };
                if matches!(first, Part::Q) && s[0] == b'0' {
                    continue;
                }
                let mut next = caps;
                let ok = match first {
                    Part::Yyyy => set(&mut next.yyyy, value),
                    Part::Yy => set(&mut next.yy, value),
                    Part::YyNext => set(&mut next.yy_next, value),
                    Part::YyEnd => set(&mut next.yy_end, value),
                    _ => set(&mut next.index, value),
                };
                if ok {
                    pending.push((part + 1, at + n, next));
                }
            }
        }
        found
    }
}

/// Values read from a label. A placeholder that appears twice must read the same value.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Captures {
    pub yyyy: Option<u32>,
    pub yy: Option<u32>,
    pub yy_next: Option<u32>,
    pub yy_end: Option<u32>,
    pub index: Option<u32>,
    /// The position of the era in the scheme's list.
    pub era: Option<u32>,
    pub era_year: Option<u32>,
}

fn set(slot: &mut Option<u32>, value: u32) -> bool {
    match *slot {
        Some(v) => v == value,
        None => {
            *slot = Some(value);
            true
        }
    }
}

fn digits(s: &[u8], n: usize) -> Option<u32> {
    if s.len() < n {
        return None;
    }
    s[..n].iter().try_fold(0u32, |acc, &c| {
        c.is_ascii_digit().then(|| acc * 10 + u32::from(c - b'0'))
    })
}
