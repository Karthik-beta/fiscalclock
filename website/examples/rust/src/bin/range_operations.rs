// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{FiscalCalendar, Level};

fn main() -> Result<(), Box<dyn Error>> {
    let cal = FiscalCalendar::from_json(&fs::read_to_string("retail-4-5-4.json")?)?;

    for period in cal.overlapping(Level::Quarter, "2023-12-01".parse()?, "2024-03-01".parse()?)? {
        println!(
            "{} {} {}",
            cal.format(&period, None)?,
            period.start,
            period.end_exclusive
        );
    }

    let so_far = cal.to_date(Level::Quarter, "2024-03-15".parse()?)?;
    println!(
        "{} {} {} {}",
        cal.format(&so_far.period, None)?,
        so_far.start,
        so_far.end_exclusive,
        so_far.days
    );

    for period in cal.trailing(Level::Period, "2024-03-15".parse()?, 3)? {
        println!(
            "{} {} {}",
            cal.format(&period, None)?,
            period.start,
            period.end_exclusive
        );
    }

    Ok(())
}
