// SPDX-FileCopyrightText: The fiscalclock contributors
// SPDX-License-Identifier: MIT OR Apache-2.0
import { readFileSync } from "node:fs";
import { FiscalCalendar } from "fiscalclock";

const cal = new FiscalCalendar(readFileSync("4-4-5.json", "utf8"));

for (const year of cal.years(2021, 2023)) {
  const weeks = cal.children(year, "period").map((period) => period.weeks);
  console.log(cal.format(year), year.start, year.last_day, ...weeks);
}
