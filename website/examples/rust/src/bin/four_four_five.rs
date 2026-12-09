// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{FiscalCalendar, Level};

fn main() -> Result<(), Box<dyn Error>> {
    let cal = FiscalCalendar::from_json(&fs::read_to_string("4-4-5.json")?)?;

    for year in cal.years(2021, 2023)? {
        let weeks: Vec<String> = cal
            .children(&year, Level::Period)?
            .iter()
            .map(|period| period.weeks.map_or(String::new(), |w| w.to_string()))
            .collect();
        println!(
            "{} {} {} {}",
            cal.format(&year, None)?,
            year.start,
            year.last_day(),
            weeks.join(" ")
        );
    }

    Ok(())
}
