// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{FiscalCalendar, Level};

fn main() -> Result<(), Box<dyn Error>> {
    let cal = FiscalCalendar::from_json(&fs::read_to_string("april-march.json")?)?;

    let here = cal.locate("2025-06-30".parse()?)?;
    println!(
        "{} | {}",
        cal.format(&here.year, None)?,
        cal.format(&here.quarter, None)?
    );

    for quarter in cal.children(&here.year, Level::Quarter)? {
        println!(
            "{} {} {}",
            cal.format(&quarter, None)?,
            quarter.start,
            quarter.last_day()
        );
    }

    Ok(())
}
