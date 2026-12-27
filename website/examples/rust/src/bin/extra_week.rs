// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
use std::error::Error;
use std::fs;

use fiscalclock::{FiscalCalendar, Level};

fn main() -> Result<(), Box<dyn Error>> {
    for name in ["retail-4-5-4.json", "last-saturday-september.json"] {
        let cal = FiscalCalendar::from_json(&fs::read_to_string(name)?)?;
        let year = cal.period(Level::Year, 2023, None)?;
        println!(
            "{} {} {} {}",
            name,
            year.weeks.ok_or("whole weeks")?,
            year.start,
            year.last_day()
        );
        for period in cal.children(&year, Level::Period)? {
            if period.has_extra_week {
                println!(
                    " period {} {} {} {}",
                    period.index.ok_or("a period has an index")?,
                    period.weeks.ok_or("whole weeks")?,
                    period.start,
                    period.last_day()
                );
            }
        }
    }
    Ok(())
}
