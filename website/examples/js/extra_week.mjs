// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

for (const name of ["retail-4-5-4.json", "last-saturday-september.json"]) {
  const cal = new FiscalCalendar(readFileSync(name, "utf8"));
  const year = cal.period("year", 2023);
  console.log(name, year.weeks, year.start, year.last_day);
  for (const period of cal.children(year, "period")) {
    if (period.has_extra_week) {
      console.log(" period", period.index, period.weeks, period.start, period.last_day);
    }
  }
}
