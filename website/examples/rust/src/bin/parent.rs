// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{FiscalCalendar, Level};

fn main() -> Result<(), Box<dyn Error>> {
    let cal = FiscalCalendar::from_json(&fs::read_to_string("retail-4-5-4.json")?)?;

    let week = cal.period(Level::Week, 2023, Some(53))?;
    let period = cal.parent(&week)?;
    let quarter = cal.parent(&period)?;
    let year = cal.parent(&quarter)?;
    println!(
        "{} -> {} -> {} -> {}",
        cal.format(&week, None)?,
        cal.format(&period, None)?,
        cal.format(&quarter, None)?,
        cal.format(&year, None)?
    );

    Ok(())
}
