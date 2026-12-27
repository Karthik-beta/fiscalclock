// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{Details, FiscalCalendar};

fn main() -> Result<(), Box<dyn Error>> {
    let labels = FiscalCalendar::from_json(&fs::read_to_string("short-year-labels.json")?)?;

    if let Err(error) = labels.parse("FY26 Q3") {
        println!("{}", error.code);
        if let Some(Details::Candidates(candidates)) = &error.details {
            for c in candidates {
                println!("{} {} {}", c.scheme, c.period.start, c.period.last_day());
            }
        }
    }

    let cal = FiscalCalendar::from_json(&fs::read_to_string("last-saturday-september.json")?)?;

    let quarter = cal.parse("Q1 FY23")?;
    println!(
        "{} {} {} {} {}",
        quarter.level.name(),
        quarter.year,
        quarter.index.ok_or("a quarter has an index")?,
        quarter.start,
        quarter.last_day()
    );

    if let Err(error) = cal.parse("q1 fy23") {
        println!("{}", error.code);
    }
    Ok(())
}
